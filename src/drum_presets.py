"""
Sistema di Preset Ritmici per DrumMan
Permette di definire, salvare e riprodurre pattern di batteria.
Si integra con DrumMachine (audio locale) e ReaperConnector (MIDI/OSC).
"""
import time
import json
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path


class TimeSignature(Enum):
    """Firme temporali supportate"""
    FOUR_FOUR = (4, 4)
    THREE_FOUR = (3, 4)
    TWO_FOUR = (2, 4)
    SIX_EIGHT = (6, 8)
    FIVE_FOUR = (5, 4)
    SEVEN_EIGHT = (7, 8)
    TWELVE_EIGHT = (12, 8)

    def __init__(self, numerator: int, denominator: int):
        self.numerator = numerator
        self.denominator = denominator

    @property
    def beats_per_measure(self) -> int:
        return self.numerator

    @property
    def beat_unit(self) -> float:
        return 4.0 / self.denominator


class Feel(Enum):
    """Feel/swing del pattern"""
    STRAIGHT = "straight"
    SWING = "swing"
    SHUFFLE = "shuffle"
    LATIN = "latin"


@dataclass
class DrumHit:
    """Singolo colpo nel pattern"""
    drum: str           # kick, snare, hihat, crash, tom1, tom2
    position: float     # Posizione in beat (es. 0.0, 0.5, 1.0, 1.5...)
    velocity: float = 1.0  # 0.0 - 1.0
    accent: bool = False   # Accento (velocità +20%)

    def __post_init__(self):
        self.velocity = max(0.0, min(1.0, self.velocity))


@dataclass
class DrumPattern:
    """Pattern di batteria completo"""
    name: str
    category: str           # rock, jazz, funk, latin, metal, pop, etc.
    time_signature: TimeSignature = TimeSignature.FOUR_FOUR
    bpm: int = 120
    feel: Feel = Feel.STRAIGHT
    swing_amount: float = 0.0  # 0.0 = straight, 0.33 = triplet, 0.5 = shuffle
    length_bars: int = 1       # Lunghezza in misure
    hits: List[DrumHit] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    description: str = ""

    def get_total_beats(self) -> float:
        """Totale beat nel pattern"""
        return self.length_bars * self.time_signature.beats_per_measure

    def get_hits_in_bar(self, bar: int) -> List[DrumHit]:
        """Colpi in una specifica misura (0-indexed)"""
        start_beat = bar * self.time_signature.beats_per_measure
        end_beat = start_beat + self.time_signature.beats_per_measure
        return [h for h in self.hits if start_beat <= h.position < end_beat]

    def add_hit(self, drum: str, position: float, velocity: float = 1.0, accent: bool = False):
        """Aggiunge un colpo al pattern"""
        self.hits.append(DrumHit(drum, position, velocity, accent))

    def quantize(self, grid: float = 0.25):
        """Quantizza i colpi alla griglia specificata (in beat)"""
        for hit in self.hits:
            hit.position = round(hit.position / grid) * grid


class PatternPlayer:
    """Player per pattern ritmici - suona via DrumMachine e/o invia a REAPER"""

    def __init__(self, drum_machine=None, reaper_connector=None):
        self.drum_machine = drum_machine
        self.reaper_connector = reaper_connector
        self.current_pattern: Optional[DrumPattern] = None
        self.is_playing = False
        self.loop = True
        self.current_bar = 0
        self.start_time = 0.0
        self.pattern_start_time = 0.0
        
        # Callback per eventi
        self.on_hit_callback: Optional[callable] = None
        self.on_bar_callback: Optional[callable] = None
        self.on_pattern_end_callback: Optional[callable] = None

    def load_pattern(self, pattern: DrumPattern):
        """Carica un pattern"""
        self.current_pattern = pattern
        self.current_bar = 0

    def play(self, loop: bool = True):
        """Avvia la riproduzione"""
        if not self.current_pattern:
            return False
        
        self.loop = loop
        self.is_playing = True
        self.start_time = time.time()
        self.pattern_start_time = self.start_time
        self.current_bar = 0
        return True

    def stop(self):
        """Ferma la riproduzione"""
        self.is_playing = False

    def update(self) -> bool:
        """
        Aggiorna il player - chiamare ogni frame.
        Returns True se il pattern è finito (e non in loop).
        """
        if not self.is_playing or not self.current_pattern:
            return False

        pattern = self.current_pattern
        elapsed = time.time() - self.pattern_start_time
        
        # Calcola beat corrente
        beat_duration = 60.0 / pattern.bpm
        current_beat = elapsed / beat_duration
        total_beats = pattern.get_total_beats()
        
        # Controlla cambio misura
        new_bar = int(current_beat / pattern.time_signature.beats_per_measure)
        if new_bar != self.current_bar and new_bar < pattern.length_bars:
            self.current_bar = new_bar
            if self.on_bar_callback:
                self.on_bar_callback(new_bar, pattern)

        # Controlla fine pattern
        if current_beat >= total_beats:
            if self.loop:
                # Riavvia
                self.pattern_start_time = time.time()
                self.current_bar = 0
                if self.on_pattern_end_callback:
                    self.on_pattern_end_callback(pattern)
            else:
                self.is_playing = False
                if self.on_pattern_end_callback:
                    self.on_pattern_end_callback(pattern)
                return True  # Pattern finito

        # Processa colpi per il beat corrente
        self._process_hits(current_beat, beat_duration)
        return False

    def _process_hits(self, current_beat: float, beat_duration: float):
        """Processa i colpi che devono suonare ora"""
        if not self.current_pattern:
            return

        pattern = self.current_pattern
        tolerance = beat_duration * 0.02  # 2% di tolleranza

        for hit in pattern.hits:
            hit_beat = hit.position
            
            # Applica swing se necessario
            if pattern.feel != Feel.STRAIGHT and pattern.swing_amount > 0:
                hit_beat = self._apply_swing(hit_beat, pattern)

            # Controlla se è il momento di suonare
            if abs(current_beat - hit_beat) < tolerance:
                self._trigger_hit(hit)

    def _apply_swing(self, beat: float, pattern: DrumPattern) -> float:
        """Applica swing/shuffle al beat"""
        if pattern.feel == Feel.STRAIGHT:
            return beat
        
        beat_in_measure = beat % pattern.time_signature.beats_per_measure
        beat_fraction = beat_in_measure - int(beat_in_measure)
        
        # Swing su ottavi (beat 0.5, 1.5, 2.5, etc.)
        if pattern.feel in [Feel.SWING, Feel.SHUFFLE]:
            if abs(beat_fraction - 0.5) < 0.01:  # È un ottavo "debole"
                return beat + (pattern.swing_amount * 0.5)
        
        return beat

    def _trigger_hit(self, hit: DrumHit):
        """Esegue un colpo"""
        velocity = hit.velocity
        if hit.accent:
            velocity = min(1.0, velocity * 1.2)

        # Suona localmente
        if self.drum_machine:
            self.drum_machine.play_sound(hit.drum, velocity)

        # Invia a REAPER
        if self.reaper_connector and self.reaper_connector.enabled:
            self.reaper_connector.send_trigger(hit.drum, velocity)

        # Callback
        if self.on_hit_callback:
            self.on_hit_callback(hit, velocity, self.current_bar)

    def get_progress(self) -> float:
        """Restituisce progresso 0-1 del pattern corrente"""
        if not self.current_pattern or not self.is_playing:
            return 0.0
        
        elapsed = time.time() - self.pattern_start_time
        beat_duration = 60.0 / self.current_pattern.bpm
        total_beats = self.current_pattern.get_total_beats()
        current_beat = elapsed / beat_duration
        
        return min(1.0, current_beat / total_beats)

    def set_bpm(self, bpm: int):
        """Cambia BPM in tempo reale"""
        if self.current_pattern:
            self.current_pattern.bpm = bpm


class PresetManager:
    """Gestore per librerie di preset ritmici"""

    def __init__(self, preset_dir: str = "presets"):
        self.preset_dir = Path(preset_dir)
        self.preset_dir.mkdir(exist_ok=True)
        self.presets: Dict[str, DrumPattern] = {}
        self.categories: Dict[str, List[str]] = {}
        self._load_builtins()
        self._load_from_disk()

    def _load_builtins(self):
        """Carica i preset built-in"""
        builtins = self._create_builtin_presets()
        for pattern in builtins:
            self.presets[pattern.name] = pattern
            if pattern.category not in self.categories:
                self.categories[pattern.category] = []
            self.categories[pattern.category].append(pattern.name)

    def _create_builtin_presets(self) -> List[DrumPattern]:
        """Crea i preset built-in"""
        presets = []

        # ===== ROCK =====
        presets.append(self._create_rock_basic())
        presets.append(self._create_rock_hard())
        presets.append(self._create_rock_ballad())

        # ===== FUNK =====
        presets.append(self._create_funk_basic())
        presets.append(self._create_funk_james_brown())
        presets.append(self._create_funk_disco())

        # ===== JAZZ =====
        presets.append(self._create_jazz_swing())
        presets.append(self._create_jazz_bebop())
        presets.append(self._create_jazz_ballad())

        # ===== LATIN =====
        presets.append(self._create_latin_bossa_nova())
        presets.append(self._create_latin_samba())
        presets.append(self._create_latin_mambo())

        # ===== METAL =====
        presets.append(self._create_metal_basic())
        presets.append(self._create_metal_double_kick())
        presets.append(self._create_metal_blast_beat())

        # ===== POP =====
        presets.append(self._create_pop_basic())
        presets.append(self._create_pop_80s())
        presets.append(self._create_pop_ballad())

        # ===== BLUES =====
        presets.append(self._create_blues_shuffle())
        presets.append(self._create_blues_slow())

        # ===== REGGAE =====
        presets.append(self._create_reggae_one_drop())
        presets.append(self._create_reggae_rockers())

        # ===== HIP HOP =====
        presets.append(self._create_hiphop_boom_bap())
        presets.append(self._create_hiphop_trap())

        # ===== ELECTRONIC =====
        presets.append(self._create_electronic_house())
        presets.append(self._create_electronic_techno())
        presets.append(self._create_electronic_dnb())

        return presets

    # ----- ROCK -----
    def _create_rock_basic(self) -> DrumPattern:
        p = DrumPattern(
            name="Rock Basic",
            category="rock",
            bpm=120,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=2,
            description="Pattern rock classico 4/4 - Kick su 1 e 3, Snare su 2 e 4, Hi-hat ottavi",
            tags=["classic", "beginner"]
        )
        # Bar 1
        p.add_hit("kick", 0.0, 1.0, True)
        p.add_hit("hihat", 0.0, 0.7)
        p.add_hit("hihat", 0.5, 0.6)
        p.add_hit("snare", 1.0, 1.0, True)
        p.add_hit("hihat", 1.0, 0.7)
        p.add_hit("hihat", 1.5, 0.6)
        p.add_hit("kick", 2.0, 0.9)
        p.add_hit("hihat", 2.0, 0.7)
        p.add_hit("hihat", 2.5, 0.6)
        p.add_hit("snare", 3.0, 1.0, True)
        p.add_hit("hihat", 3.0, 0.7)
        p.add_hit("hihat", 3.5, 0.6)
        # Bar 2 (variation)
        p.add_hit("kick", 4.0, 1.0, True)
        p.add_hit("hihat", 4.0, 0.7)
        p.add_hit("hihat", 4.5, 0.6)
        p.add_hit("snare", 5.0, 1.0, True)
        p.add_hit("hihat", 5.0, 0.7)
        p.add_hit("hihat", 5.5, 0.6)
        p.add_hit("kick", 6.0, 0.9)
        p.add_hit("kick", 6.5, 0.7)  # Double kick
        p.add_hit("hihat", 6.0, 0.7)
        p.add_hit("hihat", 6.5, 0.6)
        p.add_hit("snare", 7.0, 1.0, True)
        p.add_hit("hihat", 7.0, 0.7)
        p.add_hit("crash", 7.0, 0.8, True)
        p.add_hit("hihat", 7.5, 0.6)
        return p

    def _create_rock_hard(self) -> DrumPattern:
        p = DrumPattern(
            name="Hard Rock",
            category="rock",
            bpm=140,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=2,
            description="Hard rock con doppio kick e crash accentati",
            tags=["hard", "driving"]
        )
        for bar in range(2):
            base = bar * 4
            p.add_hit("kick", base + 0.0, 1.0, True)
            p.add_hit("kick", base + 0.5, 0.6)
            p.add_hit("hihat", base + 0.0, 0.8)
            p.add_hit("hihat", base + 0.25, 0.5)
            p.add_hit("hihat", base + 0.5, 0.8)
            p.add_hit("hihat", base + 0.75, 0.5)
            p.add_hit("snare", base + 1.0, 1.0, True)
            p.add_hit("hihat", base + 1.0, 0.8)
            p.add_hit("hihat", base + 1.25, 0.5)
            p.add_hit("hihat", base + 1.5, 0.8)
            p.add_hit("hihat", base + 1.75, 0.5)
            p.add_hit("kick", base + 2.0, 1.0)
            p.add_hit("kick", base + 2.5, 0.7)
            p.add_hit("hihat", base + 2.0, 0.8)
            p.add_hit("hihat", base + 2.25, 0.5)
            p.add_hit("hihat", base + 2.5, 0.8)
            p.add_hit("hihat", base + 2.75, 0.5)
            p.add_hit("snare", base + 3.0, 1.0, True)
            p.add_hit("crash", base + 3.0, 0.7, True)
            p.add_hit("hihat", base + 3.0, 0.8)
            p.add_hit("hihat", base + 3.25, 0.5)
            p.add_hit("hihat", base + 3.5, 0.8)
            p.add_hit("hihat", base + 3.75, 0.5)
        return p

    def _create_rock_ballad(self) -> DrumPattern:
        p = DrumPattern(
            name="Rock Ballad",
            category="rock",
            bpm=72,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=2,
            description="Ballad rock lenta - pattern spazioso con ride",
            tags=["slow", "ballad", "ride"]
        )
        for bar in range(2):
            base = bar * 4
            p.add_hit("kick", base + 0.0, 0.9, True)
            p.add_hit("ride", base + 0.0, 0.6)
            p.add_hit("ride", base + 0.5, 0.5)
            p.add_hit("snare", base + 1.0, 0.8, True)
            p.add_hit("ride", base + 1.0, 0.6)
            p.add_hit("ride", base + 1.5, 0.5)
            p.add_hit("kick", base + 2.0, 0.7)
            p.add_hit("ride", base + 2.0, 0.6)
            p.add_hit("ride", base + 2.5, 0.5)
            p.add_hit("snare", base + 3.0, 0.8, True)
            p.add_hit("ride", base + 3.0, 0.6)
            p.add_hit("ride", base + 3.5, 0.5)
        return p

    # ----- FUNK -----
    def _create_funk_basic(self) -> DrumPattern:
        p = DrumPattern(
            name="Funk Basic",
            category="funk",
            bpm=100,
            time_signature=TimeSignature.FOUR_FOUR,
            feel=Feel.STRAIGHT,
            length_bars=2,
            description="Funk classico - ghost notes sullo snare, hi-hat 16esimi",
            tags=["ghost_notes", "syncopated"]
        )
        # Bar 1
        p.add_hit("kick", 0.0, 1.0, True)
        p.add_hit("hihat", 0.0, 0.8)
        p.add_hit("hihat", 0.25, 0.5)
        p.add_hit("snare", 0.5, 0.3)  # Ghost
        p.add_hit("hihat", 0.5, 0.8)
        p.add_hit("hihat", 0.75, 0.5)
        p.add_hit("snare", 1.0, 1.0, True)
        p.add_hit("hihat", 1.0, 0.8)
        p.add_hit("hihat", 1.25, 0.5)
        p.add_hit("kick", 1.5, 0.8)
        p.add_hit("hihat", 1.5, 0.8)
        p.add_hit("hihat", 1.75, 0.5)
        p.add_hit("snare", 2.0, 0.3)  # Ghost
        p.add_hit("hihat", 2.0, 0.8)
        p.add_hit("hihat", 2.25, 0.5)
        p.add_hit("kick", 2.5, 0.9)
        p.add_hit("hihat", 2.5, 0.8)
        p.add_hit("hihat", 2.75, 0.5)
        p.add_hit("snare", 3.0, 1.0, True)
        p.add_hit("hihat", 3.0, 0.8)
        p.add_hit("hihat", 3.25, 0.5)
        p.add_hit("kick", 3.5, 0.8)
        p.add_hit("hihat", 3.5, 0.8)
        p.add_hit("hihat", 3.75, 0.5)
        # Bar 2
        p.add_hit("kick", 4.0, 1.0, True)
        p.add_hit("hihat", 4.0, 0.8)
        p.add_hit("hihat", 4.25, 0.5)
        p.add_hit("snare", 4.5, 0.3)
        p.add_hit("hihat", 4.5, 0.8)
        p.add_hit("hihat", 4.75, 0.5)
        p.add_hit("snare", 5.0, 1.0, True)
        p.add_hit("hihat", 5.0, 0.8)
        p.add_hit("hihat", 5.25, 0.5)
        p.add_hit("kick", 5.5, 0.8)
        p.add_hit("kick", 5.75, 0.6)  # Double kick funk
        p.add_hit("hihat", 5.5, 0.8)
        p.add_hit("hihat", 5.75, 0.5)
        p.add_hit("snare", 6.0, 0.3)
        p.add_hit("hihat", 6.0, 0.8)
        p.add_hit("hihat", 6.25, 0.5)
        p.add_hit("kick", 6.5, 0.9)
        p.add_hit("hihat", 6.5, 0.8)
        p.add_hit("hihat", 6.75, 0.5)
        p.add_hit("snare", 7.0, 1.0, True)
        p.add_hit("hihat", 7.0, 0.8)
        p.add_hit("hihat", 7.25, 0.5)
        p.add_hit("kick", 7.5, 0.8)
        p.add_hit("hihat", 7.5, 0.8)
        p.add_hit("hihat", 7.75, 0.5)
        return p

    def _create_funk_james_brown(self) -> DrumPattern:
        p = DrumPattern(
            name="James Brown Funk",
            category="funk",
            bpm=110,
            time_signature=TimeSignature.FOUR_FOUR,
            feel=Feel.STRAIGHT,
            length_bars=2,
            description="Stile Clyde Stubblefield - heavy syncopation, ghost notes",
            tags=["clyde_stubblefield", "syncopated", "classic"]
        )
        # Pattern iconico "Funky Drummer" style
        hits_data = [
            (0.0, "kick", 1.0, True), (0.0, "hihat", 0.8),
            (0.25, "hihat", 0.4), (0.5, "hihat", 0.8),
            (0.5, "snare", 0.25), (0.75, "hihat", 0.4),
            (1.0, "snare", 1.0, True), (1.0, "hihat", 0.8),
            (1.25, "hihat", 0.4), (1.5, "hihat", 0.8),
            (1.5, "kick", 0.7), (1.75, "hihat", 0.4),
            (2.0, "snare", 0.25), (2.0, "hihat", 0.8),
            (2.25, "hihat", 0.4), (2.5, "kick", 0.9),
            (2.5, "hihat", 0.8), (2.75, "hihat", 0.4),
            (3.0, "snare", 1.0, True), (3.0, "hihat", 0.8),
            (3.25, "hihat", 0.4), (3.5, "hihat", 0.8),
            (3.5, "kick", 0.7), (3.75, "hihat", 0.4),
            # Bar 2
            (4.0, "kick", 1.0, True), (4.0, "hihat", 0.8),
            (4.25, "hihat", 0.4), (4.5, "hihat", 0.8),
            (4.5, "snare", 0.25), (4.75, "hihat", 0.4),
            (5.0, "snare", 1.0, True), (5.0, "hihat", 0.8),
            (5.25, "hihat", 0.4), (5.5, "kick", 0.8),
            (5.5, "hihat", 0.8), (5.75, "hihat", 0.4),
            (6.0, "kick", 0.7), (6.0, "snare", 0.25),
            (6.0, "hihat", 0.8), (6.25, "hihat", 0.4),
            (6.5, "kick", 0.9), (6.5, "hihat", 0.8),
            (6.75, "hihat", 0.4), (7.0, "snare", 1.0, True),
            (7.0, "hihat", 0.8), (7.0, "crash", 0.6, True),
            (7.25, "hihat", 0.4), (7.5, "hihat", 0.8),
            (7.5, "kick", 0.7), (7.75, "hihat", 0.4),
        ]
        for pos, drum, vel, *acc in hits_data:
            accent = acc[0] if acc else False
            p.add_hit(drum, pos, vel, accent)
        return p

    def _create_funk_disco(self) -> DrumPattern:
        p = DrumPattern(
            name="Disco Funk",
            category="funk",
            bpm=120,
            time_signature=TimeSignature.FOUR_FOUR,
            feel=Feel.STRAIGHT,
            length_bars=2,
            description="Four-on-the-floor disco con offbeat hi-hat aperto",
            tags=["disco", "four_on_floor", "dance"]
        )
        for bar in range(2):
            base = bar * 4
            # Four on the floor kick
            for beat in [0, 1, 2, 3]:
                p.add_hit("kick", base + beat, 0.9, True)
            # Snare su 2 e 4
            p.add_hit("snare", base + 1.0, 1.0, True)
            p.add_hit("snare", base + 3.0, 1.0, True)
            # Hi-hat 8th notes con accento sugli offbeat
            for i in range(8):
                pos = base + i * 0.5
                vel = 0.7 if i % 2 == 1 else 0.5  # Accento sugli offbeat
                p.add_hit("hihat", pos, vel)
            # Open hi-hat sugli offbeat
            for beat in [0.5, 1.5, 2.5, 3.5]:
                p.add_hit("hihat", base + beat, 0.6)  # Simula open hat
        return p

    # ----- JAZZ -----
    def _create_jazz_swing(self) -> DrumPattern:
        p = DrumPattern(
            name="Jazz Swing",
            category="jazz",
            bpm=180,
            time_signature=TimeSignature.FOUR_FOUR,
            feel=Feel.SWING,
            swing_amount=0.66,  # Triplet feel
            length_bars=4,
            description="Swing classico - ride pattern spang-spang-a-lang, hi-hat su 2 e 4",
            tags=["swing", "ride", "classic", "bebop"]
        )
        for bar in range(4):
            base = bar * 4
            # Ride pattern: 1, 2&, 3, 4& (triplet feel)
            ride_positions = [0.0, 0.66, 1.0, 1.66, 2.0, 2.66, 3.0, 3.66]
            for pos in ride_positions:
                p.add_hit("ride", base + pos, 0.6 if pos % 1 == 0 else 0.4)
            # Hi-hat su 2 e 4 (chick)
            p.add_hit("hihat", base + 1.0, 0.7, True)
            p.add_hit("hihat", base + 3.0, 0.7, True)
            # Kick "feathering" - leggero su tutti i quarti
            for beat in [0, 1, 2, 3]:
                p.add_hit("kick", base + beat, 0.25)
            # Snare comping - variabile
            if bar % 2 == 0:
                p.add_hit("snare", base + 2.33, 0.4)  # Triplet after 2
            else:
                p.add_hit("snare", base + 0.66, 0.4)
                p.add_hit("snare", base + 3.33, 0.3)
        return p

    def _create_jazz_bebop(self) -> DrumPattern:
        p = DrumPattern(
            name="Bebop Fast",
            category="jazz",
            bpm=240,
            time_signature=TimeSignature.FOUR_FOUR,
            feel=Feel.SWING,
            swing_amount=0.66,
            length_bars=4,
            description="Bebop veloce - ride costante, comping attivo",
            tags=["fast", "bebop", "comping"]
        )
        for bar in range(4):
            base = bar * 4
            # Ride costante su ogni triplet
            for i in range(12):  # 4 beats * 3 triplets
                pos = base + i * (1.0/3)
                p.add_hit("ride", pos, 0.5 if i % 3 == 0 else 0.3)
            # Hi-hat 2 e 4
            p.add_hit("hihat", base + 1.0, 0.8)
            p.add_hit("hihat", base + 3.0, 0.8)
            # Kick feathering
            for beat in [0, 1, 2, 3]:
                p.add_hit("kick", base + beat, 0.2)
            # Snare comping più denso
            comping_positions = [0.66, 1.66, 2.66, 3.66]
            for pos in comping_positions:
                if hash(str(base + pos)) % 3 != 0:  # Pseudo-random
                    p.add_hit("snare", base + pos, 0.35)
        return p

    def _create_jazz_ballad(self) -> DrumPattern:
        p = DrumPattern(
            name="Jazz Ballad Brushes",
            category="jazz",
            bpm=60,
            time_signature=TimeSignature.FOUR_FOUR,
            feel=Feel.SWING,
            swing_amount=0.5,
            length_bars=4,
            description="Ballad jazz con spazzole - pattern lento e espressivo",
            tags=["ballad", "brushes", "slow", "expressive"]
        )
        for bar in range(4):
            base = bar * 4
            # Brush sweep su 1 e 3, tap su 2 e 4
            p.add_hit("snare", base + 0.0, 0.4)  # Sweep
            p.add_hit("snare", base + 1.0, 0.6, True)  # Tap
            p.add_hit("snare", base + 2.0, 0.4)  # Sweep
            p.add_hit("snare", base + 3.0, 0.6, True)  # Tap
            # Ride delicato
            for beat in [0, 1, 2, 3]:
                p.add_hit("ride", base + beat, 0.3)
                p.add_hit("ride", base + beat + 0.5, 0.2)
            # Kick molto leggero
            p.add_hit("kick", base + 0.0, 0.2)
            p.add_hit("kick", base + 2.0, 0.15)
        return p

    # ----- LATIN -----
    def _create_latin_bossa_nova(self) -> DrumPattern:
        p = DrumPattern(
            name="Bossa Nova",
            category="latin",
            bpm=120,
            time_signature=TimeSignature.FOUR_FOUR,
            feel=Feel.LATIN,
            length_bars=2,
            description="Bossa nova - pattern caratteristico con rim click e partido alto",
            tags=["bossa", "brazil", "jobim", "rim_click"]
        )
        # Pattern classico 2 bar
        # Bar 1
        p.add_hit("kick", 0.0, 0.8, True)
        p.add_hit("hihat", 0.0, 0.5)
        p.add_hit("snare", 0.5, 0.4)  # Rim click
        p.add_hit("hihat", 0.5, 0.4)
        p.add_hit("kick", 1.0, 0.5)
        p.add_hit("hihat", 1.0, 0.5)
        p.add_hit("snare", 1.5, 0.4)  # Rim click
        p.add_hit("hihat", 1.5, 0.4)
        p.add_hit("kick", 2.0, 0.8)
        p.add_hit("hihat", 2.0, 0.5)
        p.add_hit("snare", 2.5, 0.4)
        p.add_hit("hihat", 2.5, 0.4)
        p.add_hit("kick", 3.0, 0.5)
        p.add_hit("hihat", 3.0, 0.5)
        p.add_hit("snare", 3.5, 0.6, True)  # Accent
        p.add_hit("hihat", 3.5, 0.4)
        # Bar 2
        p.add_hit("kick", 4.0, 0.8, True)
        p.add_hit("hihat", 4.0, 0.5)
        p.add_hit("snare", 4.5, 0.4)
        p.add_hit("hihat", 4.5, 0.4)
        p.add_hit("kick", 5.0, 0.5)
        p.add_hit("hihat", 5.0, 0.5)
        p.add_hit("snare", 5.5, 0.4)
        p.add_hit("hihat", 5.5, 0.4)
        p.add_hit("kick", 6.0, 0.8)
        p.add_hit("hihat", 6.0, 0.5)
        p.add_hit("snare", 6.5, 0.4)
        p.add_hit("hihat", 6.5, 0.4)
        p.add_hit("kick", 7.0, 0.5)
        p.add_hit("hihat", 7.0, 0.5)
        p.add_hit("snare", 7.5, 0.6, True)
        p.add_hit("hihat", 7.5, 0.4)
        return p

    def _create_latin_samba(self) -> DrumPattern:
        p = DrumPattern(
            name="Samba",
            category="latin",
            bpm=220,
            time_signature=TimeSignature.TWO_FOUR,  # 2/4 per samba
            feel=Feel.LATIN,
            length_bars=4,
            description="Samba brasiliano - surdo pattern, tamborim, caixa",
            tags=["samba", "brazil", "carnival", "fast"]
        )
        for bar in range(4):
            base = bar * 2  # 2 beats per bar in 2/4
            # Surdo (kick) - pattern: 1, &a2
            p.add_hit("kick", base + 0.0, 1.0, True)
            p.add_hit("kick", base + 1.25, 0.7)
            p.add_hit("kick", base + 1.5, 0.6)
            # Tamborim (hihat) - 16th notes
            for i in range(8):
                p.add_hit("hihat", base + i * 0.25, 0.5 if i % 2 == 0 else 0.3)
            # Caixa (snare) - pattern syncopato
            p.add_hit("snare", base + 0.5, 0.4)
            p.add_hit("snare", base + 0.75, 0.3)
            p.add_hit("snare", base + 1.0, 0.6, True)
        return p

    def _create_latin_mambo(self) -> DrumPattern:
        p = DrumPattern(
            name="Mambo",
            category="latin",
            bpm=180,
            time_signature=TimeSignature.FOUR_FOUR,
            feel=Feel.LATIN,
            length_bars=2,
            description="Mambo cubano - conga pattern adattato, cowbell",
            tags=["mambo", "cuba", "cowbell", "conga"]
        )
        for bar in range(2):
            base = bar * 4
            # Kick - tumbao pattern
            p.add_hit("kick", base + 0.0, 0.9, True)
            p.add_hit("kick", base + 0.5, 0.5)
            p.add_hit("kick", base + 2.0, 0.7)
            p.add_hit("kick", base + 2.5, 0.5)
            p.add_hit("kick", base + 3.0, 0.4)
            # Cowbell (ride) - pattern costante
            for i in range(8):
                pos = base + i * 0.5
                vel = 0.7 if i % 2 == 0 else 0.5
                p.add_hit("ride", pos, vel)
            # Snare - conga slap
            p.add_hit("snare", base + 1.0, 0.6, True)
            p.add_hit("snare", base + 2.0, 0.4)
            p.add_hit("snare", base + 3.0, 0.7, True)
            # Hi-hat foot su 2 e 4
            p.add_hit("hihat", base + 1.0, 0.5)
            p.add_hit("hihat", base + 3.0, 0.5)
        return p

    # ----- METAL -----
    def _create_metal_basic(self) -> DrumPattern:
        p = DrumPattern(
            name="Metal Basic",
            category="metal",
            bpm=160,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=2,
            description="Metal base - doppio kick, blast beats su snare",
            tags=["double_kick", "blast", "aggressive"]
        )
        for bar in range(2):
            base = bar * 4
            # Double kick costante 16th
            for i in range(16):
                pos = base + i * 0.25
                vel = 0.9 if i % 4 == 0 else 0.6
                p.add_hit("kick", pos, vel)
            # Snare su 2 e 4 con ghost
            p.add_hit("snare", base + 1.0, 1.0, True)
            p.add_hit("snare", base + 1.25, 0.3)  # Ghost
            p.add_hit("snare", base + 3.0, 1.0, True)
            p.add_hit("snare", base + 3.25, 0.3)
            # Crash su 1
            p.add_hit("crash", base + 0.0, 0.8, True)
            p.add_hit("crash", base + 4.0, 0.8, True)  # Next bar
            # China su 3 e
            p.add_hit("crash", base + 2.75, 0.6)
        return p

    def _create_metal_double_kick(self) -> DrumPattern:
        p = DrumPattern(
            name="Double Kick Groove",
            category="metal",
            bpm=140,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=2,
            description="Groove double kick con pattern sincopato",
            tags=["double_kick", "groove", "syncopated"]
        )
        hits = [
            (0.0, "kick", 1.0, True), (0.0, "hihat", 0.7),
            (0.125, "kick", 0.5), (0.25, "hihat", 0.5),
            (0.375, "kick", 0.5), (0.5, "hihat", 0.7),
            (0.625, "kick", 0.5), (0.75, "hihat", 0.5),
            (1.0, "snare", 1.0, True), (1.0, "hihat", 0.7),
            (1.125, "kick", 0.5), (1.25, "hihat", 0.5),
            (1.375, "kick", 0.5), (1.5, "hihat", 0.7),
            (1.625, "kick", 0.5), (1.75, "hihat", 0.5),
            (2.0, "kick", 1.0, True), (2.0, "hihat", 0.7),
            (2.125, "kick", 0.5), (2.25, "hihat", 0.5),
            (2.375, "kick", 0.5), (2.5, "hihat", 0.7),
            (2.625, "kick", 0.5), (2.75, "hihat", 0.5),
            (3.0, "snare", 1.0, True), (3.0, "hihat", 0.7),
            (3.125, "kick", 0.5), (3.25, "hihat", 0.5),
            (3.375, "kick", 0.5), (3.5, "hihat", 0.7),
            (3.625, "kick", 0.5), (3.75, "hihat", 0.5),
        ]
        for bar in range(2):
            base = bar * 4
            for pos, drum, vel, *acc in hits:
                accent = acc[0] if acc else False
                p.add_hit(drum, base + pos, vel, accent)
        return p

    def _create_metal_blast_beat(self) -> DrumPattern:
        p = DrumPattern(
            name="Blast Beat",
            category="metal",
            bpm=200,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=1,
            description="Blast beat tradizionale - kick/snare alternati 16th, ride costante",
            tags=["blast", "extreme", "grind", "death_metal"]
        )
        for i in range(16):
            pos = i * 0.25
            # Kick e snare alternati
            if i % 2 == 0:
                p.add_hit("kick", pos, 0.9)
            else:
                p.add_hit("snare", pos, 0.9)
            # Ride costante
            p.add_hit("ride", pos, 0.6 if i % 2 == 0 else 0.4)
        return p

    # ----- POP -----
    def _create_pop_basic(self) -> DrumPattern:
        p = DrumPattern(
            name="Pop Basic",
            category="pop",
            bpm=110,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=2,
            description="Pop radiofonico standard - kick 1&3, snare 2&4, hihat 8th",
            tags=["radio", "standard", "beginner"]
        )
        for bar in range(2):
            base = bar * 4
            p.add_hit("kick", base + 0.0, 0.9, True)
            p.add_hit("hihat", base + 0.0, 0.6)
            p.add_hit("hihat", base + 0.5, 0.5)
            p.add_hit("snare", base + 1.0, 0.9, True)
            p.add_hit("hihat", base + 1.0, 0.6)
            p.add_hit("hihat", base + 1.5, 0.5)
            p.add_hit("kick", base + 2.0, 0.7)
            p.add_hit("hihat", base + 2.0, 0.6)
            p.add_hit("hihat", base + 2.5, 0.5)
            p.add_hit("snare", base + 3.0, 0.9, True)
            p.add_hit("hihat", base + 3.0, 0.6)
            p.add_hit("hihat", base + 3.5, 0.5)
        return p

    def _create_pop_80s(self) -> DrumPattern:
        p = DrumPattern(
            name="80s Pop/Gated Reverb",
            category="pop",
            bpm=120,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=2,
            description="Anni 80 - gated reverb snare, kick pesante, fill di tom",
            tags=["80s", "gated_reverb", "phil_collins", "fill"]
        )
        # Bar 1
        p.add_hit("kick", 0.0, 1.0, True)
        p.add_hit("hihat", 0.0, 0.7)
        p.add_hit("hihat", 0.5, 0.5)
        p.add_hit("snare", 1.0, 1.0, True)  # Gated snare
        p.add_hit("hihat", 1.0, 0.7)
        p.add_hit("hihat", 1.5, 0.5)
        p.add_hit("kick", 2.0, 0.8)
        p.add_hit("hihat", 2.0, 0.7)
        p.add_hit("hihat", 2.5, 0.5)
        p.add_hit("snare", 3.0, 1.0, True)
        p.add_hit("hihat", 3.0, 0.7)
        p.add_hit("hihat", 3.5, 0.5)
        # Bar 2 con fill
        p.add_hit("kick", 4.0, 1.0, True)
        p.add_hit("hihat", 4.0, 0.7)
        p.add_hit("hihat", 4.5, 0.5)
        p.add_hit("snare", 5.0, 1.0, True)
        p.add_hit("hihat", 5.0, 0.7)
        p.add_hit("hihat", 5.5, 0.5)
        p.add_hit("kick", 6.0, 0.8)
        p.add_hit("hihat", 6.0, 0.7)
        # Tom fill su ultimi 2 beat
        p.add_hit("tom1", 6.5, 0.8)
        p.add_hit("tom2", 6.75, 0.8)
        p.add_hit("snare", 7.0, 1.0, True)
        p.add_hit("crash", 7.0, 0.8, True)
        p.add_hit("tom1", 7.25, 0.7)
        p.add_hit("tom2", 7.5, 0.7)
        p.add_hit("kick", 7.75, 0.6)
        return p

    def _create_pop_ballad(self) -> DrumPattern:
        p = DrumPattern(
            name="Pop Ballad",
            category="pop",
            bpm=76,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=4,
            description="Ballad pop - pattern spazioso, ride, fill delicati",
            tags=["ballad", "slow", "emotional", "ride"]
        )
        for bar in range(4):
            base = bar * 4
            p.add_hit("kick", base + 0.0, 0.8, True)
            p.add_hit("ride", base + 0.0, 0.5)
            p.add_hit("ride", base + 0.5, 0.4)
            p.add_hit("snare", base + 1.0, 0.7, True)
            p.add_hit("ride", base + 1.0, 0.5)
            p.add_hit("ride", base + 1.5, 0.4)
            p.add_hit("kick", base + 2.0, 0.5)
            p.add_hit("ride", base + 2.0, 0.5)
            p.add_hit("ride", base + 2.5, 0.4)
            p.add_hit("snare", base + 3.0, 0.7, True)
            p.add_hit("ride", base + 3.0, 0.5)
            p.add_hit("ride", base + 3.5, 0.4)
            # Fill ogni 4 bar
            if bar == 3:
                p.add_hit("tom1", base + 3.5, 0.6)
                p.add_hit("tom2", base + 3.75, 0.5)
        return p

    # ----- BLUES -----
    def _create_blues_shuffle(self) -> DrumPattern:
        p = DrumPattern(
            name="Blues Shuffle",
            category="blues",
            bpm=100,
            time_signature=TimeSignature.FOUR_FOUR,
            feel=Feel.SHUFFLE,
            swing_amount=0.5,
            length_bars=2,
            description="Shuffle blues classico - triplet feel, ride pattern",
            tags=["shuffle", "triplet", "classic", "chicago"]
        )
        for bar in range(2):
            base = bar * 4
            # Ride shuffle pattern
            for beat in range(4):
                p.add_hit("ride", base + beat, 0.6)  # Downbeat
                p.add_hit("ride", base + beat + 0.66, 0.4)  # Triplet
            # Kick su 1 e 3 (e sometimes 2&)
            p.add_hit("kick", base + 0.0, 0.8, True)
            p.add_hit("kick", base + 2.0, 0.6)
            # Snare su 2 e 4
            p.add_hit("snare", base + 1.0, 0.9, True)
            p.add_hit("snare", base + 3.0, 0.9, True)
            # Hi-hat foot su 2 e 4
            p.add_hit("hihat", base + 1.0, 0.5)
            p.add_hit("hihat", base + 3.0, 0.5)
        return p

    def _create_blues_slow(self) -> DrumPattern:
        p = DrumPattern(
            name="Slow Blues 12/8",
            category="blues",
            bpm=60,
            time_signature=TimeSignature.TWELVE_EIGHT,  # 12/8 feel
            feel=Feel.SHUFFLE,
            length_bars=2,
            description="Slow blues in 12/8 - feel triplo, molto espressivo",
            tags=["slow", "12_8", "expressive", "minor"]
        )
        # 12/8 = 4 gruppi di 3 ottavi
        for bar in range(2):
            base = bar * 4
            for group in range(4):
                group_start = base + group
                # Ride su ogni ottavo del gruppo
                p.add_hit("ride", group_start + 0.0, 0.5)
                p.add_hit("ride", group_start + 0.33, 0.3)
                p.add_hit("ride", group_start + 0.66, 0.4)
            # Kick su 1 e 3 (primo ottavo dei gruppi 0 e 2)
            p.add_hit("kick", base + 0.0, 0.7, True)
            p.add_hit("kick", base + 2.0, 0.5)
            # Snare su 2 e 4 (primo ottavo gruppi 1 e 3)
            p.add_hit("snare", base + 1.0, 0.8, True)
            p.add_hit("snare", base + 3.0, 0.8, True)
        return p

    # ----- REGGAE -----
    def _create_reggae_one_drop(self) -> DrumPattern:
        p = DrumPattern(
            name="Reggae One Drop",
            category="reggae",
            bpm=80,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=2,
            description="One drop - kick e snare insieme su 3, hi-hat offbeat",
            tags=["one_drop", "roots", "bob_marley", "offbeat"]
        )
        for bar in range(2):
            base = bar * 4
            # One drop: kick + snare su beat 3
            p.add_hit("kick", base + 2.0, 1.0, True)
            p.add_hit("snare", base + 2.0, 1.0, True)
            p.add_hit("crash", base + 2.0, 0.4)  # Sidestick feel
            # Hi-hat sugli offbeat (and of each beat)
            for beat in [0.5, 1.5, 2.5, 3.5]:
                p.add_hit("hihat", base + beat, 0.7)
            # Kick extra su 1 (sometimes)
            p.add_hit("kick", base + 0.0, 0.4)
        return p

    def _create_reggae_rockers(self) -> DrumPattern:
        p = DrumPattern(
            name="Reggae Rockers",
            category="reggae",
            bpm=90,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=2,
            description="Rockers - kick su 1 e 3, snare su 2 e 4, hi-hat 8th",
            tags=["rockers", "dub", "steady"]
        )
        for bar in range(2):
            base = bar * 4
            p.add_hit("kick", base + 0.0, 1.0, True)
            p.add_hit("kick", base + 2.0, 0.8)
            p.add_hit("snare", base + 1.0, 1.0, True)
            p.add_hit("snare", base + 3.0, 1.0, True)
            # Hi-hat 8th notes
            for i in range(8):
                pos = base + i * 0.5
                vel = 0.6 if i % 2 == 0 else 0.4
                p.add_hit("hihat", pos, vel)
            # Crash su 1
            p.add_hit("crash", base + 0.0, 0.3)
        return p

    # ----- HIP HOP -----
    def _create_hiphop_boom_bap(self) -> DrumPattern:
        p = DrumPattern(
            name="Boom Bap",
            category="hiphop",
            bpm=90,
            time_signature=TimeSignature.FOUR_FOUR,
            feel=Feel.SWING,
            swing_amount=0.3,
            length_bars=2,
            description="Boom bap classico - kick pesante su 1 e 3&, snare su 2 e 4",
            tags=["boom_bap", "90s", "sample", "swing"]
        )
        # Bar 1
        p.add_hit("kick", 0.0, 1.0, True)
        p.add_hit("hihat", 0.0, 0.5)
        p.add_hit("hihat", 0.5, 0.4)
        p.add_hit("snare", 1.0, 1.0, True)
        p.add_hit("hihat", 1.0, 0.5)
        p.add_hit("hihat", 1.5, 0.4)
        p.add_hit("kick", 2.0, 0.6)
        p.add_hit("kick", 2.33, 0.8)  # "And of 3" - signature boom bap
        p.add_hit("hihat", 2.0, 0.5)
        p.add_hit("hihat", 2.5, 0.4)
        p.add_hit("snare", 3.0, 1.0, True)
        p.add_hit("hihat", 3.0, 0.5)
        p.add_hit("hihat", 3.5, 0.4)
        # Bar 2
        p.add_hit("kick", 4.0, 1.0, True)
        p.add_hit("hihat", 4.0, 0.5)
        p.add_hit("hihat", 4.5, 0.4)
        p.add_hit("snare", 5.0, 1.0, True)
        p.add_hit("hihat", 5.0, 0.5)
        p.add_hit("hihat", 5.5, 0.4)
        p.add_hit("kick", 6.0, 0.6)
        p.add_hit("kick", 6.33, 0.8)
        p.add_hit("hihat", 6.0, 0.5)
        p.add_hit("hihat", 6.5, 0.4)
        p.add_hit("snare", 7.0, 1.0, True)
        p.add_hit("hihat", 7.0, 0.5)
        p.add_hit("hihat", 7.5, 0.4)
        return p

    def _create_hiphop_trap(self) -> DrumPattern:
        p = DrumPattern(
            name="Trap",
            category="hiphop",
            bpm=140,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=2,
            description="Trap moderno - hi-hat 16th/32nd rolls, 808 kick, snare su 3",
            tags=["trap", "modern", "808", "hihat_rolls"]
        )
        for bar in range(2):
            base = bar * 4
            # 808 Kick pattern
            p.add_hit("kick", base + 0.0, 1.0, True)
            p.add_hit("kick", base + 0.5, 0.4)
            p.add_hit("kick", base + 1.5, 0.6)
            p.add_hit("kick", base + 2.0, 0.9, True)
            p.add_hit("kick", base + 2.5, 0.4)
            p.add_hit("kick", base + 3.5, 0.6)
            # Snare su 3 (half-time feel)
            p.add_hit("snare", base + 1.0, 0.3)  # Ghost
            p.add_hit("snare", base + 3.0, 1.0, True)
            # Hi-hat 16th notes con rolls
            for i in range(16):
                pos = base + i * 0.25
                if i % 4 == 0:
                    vel = 0.7
                elif i % 2 == 0:
                    vel = 0.4
                else:
                    vel = 0.3
                # Roll finale
                if bar == 1 and i >= 12:
                    vel = 0.5
                p.add_hit("hihat", pos, vel)
        return p

    # ----- ELECTRONIC -----
    def _create_electronic_house(self) -> DrumPattern:
        p = DrumPattern(
            name="House 4/4",
            category="electronic",
            bpm=124,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=4,
            description="House classico - four on the floor, offbeat open hat, clap su 2 e 4",
            tags=["house", "four_on_floor", "club", "chicago"]
        )
        for bar in range(4):
            base = bar * 4
            # Four on the floor
            for beat in [0, 1, 2, 3]:
                p.add_hit("kick", base + beat, 1.0, True)
            # Clap (snare) su 2 e 4
            p.add_hit("snare", base + 1.0, 0.9, True)
            p.add_hit("snare", base + 3.0, 0.9, True)
            # Closed hat 8th
            for i in range(8):
                pos = base + i * 0.5
                p.add_hit("hihat", pos, 0.5 if i % 2 == 0 else 0.3)
            # Open hat sugli offbeat
            for beat in [0.5, 1.5, 2.5, 3.5]:
                p.add_hit("hihat", base + beat, 0.6)  # Open
            # Crash ogni 4 bar
            if bar % 4 == 0:
                p.add_hit("crash", base + 0.0, 0.5)
        return p

    def _create_electronic_techno(self) -> DrumPattern:
        p = DrumPattern(
            name="Techno",
            category="electronic",
            bpm=130,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=4,
            description="Techno - kick pesante, hi-hat minimali, percussioni sintetiche",
            tags=["techno", "minimal", "berlin", "industrial"]
        )
        for bar in range(4):
            base = bar * 4
            # Kick every beat
            for beat in [0, 1, 2, 3]:
                p.add_hit("kick", base + beat, 1.0, True)
            # Clap su 2 e 4
            p.add_hit("snare", base + 1.0, 0.8, True)
            p.add_hit("snare", base + 3.0, 0.8, True)
            # Hi-hat closed 16th (minimale)
            for i in range(16):
                pos = base + i * 0.25
                if i % 4 == 0:
                    p.add_hit("hihat", pos, 0.5)
                elif i % 2 == 0:
                    p.add_hit("hihat", pos, 0.25)
            # Percussioni sintetiche (tom) sincopate
            if bar % 2 == 0:
                p.add_hit("tom1", base + 1.25, 0.4)
                p.add_hit("tom2", base + 3.25, 0.3)
            else:
                p.add_hit("tom1", base + 0.75, 0.4)
                p.add_hit("tom2", base + 2.75, 0.3)
        return p

    def _create_electronic_dnb(self) -> DrumPattern:
        p = DrumPattern(
            name="Drum & Bass",
            category="electronic",
            bpm=174,
            time_signature=TimeSignature.FOUR_FOUR,
            length_bars=2,
            description="D&B - breakbeat pattern, kick sincopato, snare su 2 e 4",
            tags=["dnb", "breakbeat", "jungle", "fast"]
        )
        # D&B usa half-time feel: kick/snare a metà velocità
        for bar in range(2):
            base = bar * 4
            # Kick pattern sincopato
            p.add_hit("kick", base + 0.0, 1.0, True)
            p.add_hit("kick", base + 1.25, 0.7)
            p.add_hit("kick", base + 2.0, 0.8)
            p.add_hit("kick", base + 2.75, 0.6)
            # Snare su 2 e 4 (half time = beat 2 e 4 della misura 4/4)
            p.add_hit("snare", base + 1.0, 1.0, True)
            p.add_hit("snare", base + 3.0, 1.0, True)
            # Ghost snares
            p.add_hit("snare", base + 1.5, 0.3)
            p.add_hit("snare", base + 3.5, 0.3)
            # Hi-hat/ride 16th veloci
            for i in range(16):
                pos = base + i * 0.25
                vel = 0.4 if i % 2 == 0 else 0.2
                p.add_hit("hihat", pos, vel)
            # Crash su 1
            p.add_hit("crash", base + 0.0, 0.4)
        return p

    def _load_from_disk(self):
        """Carica preset da file JSON"""
        for file in self.preset_dir.glob("*.json"):
            try:
                with open(file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                pattern = self._dict_to_pattern(data)
                self.presets[pattern.name] = pattern
                if pattern.category not in self.categories:
                    self.categories[pattern.category] = []
                if pattern.name not in self.categories[pattern.category]:
                    self.categories[pattern.category].append(pattern.name)
            except Exception as e:
                print(f"[WARN] Errore caricamento preset {file}: {e}")

    def _dict_to_pattern(self, data: Dict) -> DrumPattern:
        """Converte dizionario in DrumPattern"""
        ts_data = data.get('time_signature', '4/4')
        if isinstance(ts_data, str):
            num, den = map(int, ts_data.split('/'))
            time_sig = TimeSignature((num, den))
        else:
            time_sig = TimeSignature.FOUR_FOUR

        feel_str = data.get('feel', 'straight')
        feel = Feel(feel_str) if isinstance(feel_str, str) else Feel.STRAIGHT

        hits = []
        for h in data.get('hits', []):
            hits.append(DrumHit(
                drum=h['drum'],
                position=h['position'],
                velocity=h.get('velocity', 1.0),
                accent=h.get('accent', False)
            ))

        return DrumPattern(
            name=data['name'],
            category=data['category'],
            time_signature=time_sig,
            bpm=data.get('bpm', 120),
            feel=feel,
            swing_amount=data.get('swing_amount', 0.0),
            length_bars=data.get('length_bars', 1),
            hits=hits,
            tags=data.get('tags', []),
            description=data.get('description', '')
        )

    def _pattern_to_dict(self, pattern: DrumPattern) -> Dict:
        """Converte DrumPattern in dizionario per salvataggio"""
        return {
            'name': pattern.name,
            'category': pattern.category,
            'time_signature': f"{pattern.time_signature.numerator}/{pattern.time_signature.denominator}",
            'bpm': pattern.bpm,
            'feel': pattern.feel.value,
            'swing_amount': pattern.swing_amount,
            'length_bars': pattern.length_bars,
            'hits': [
                {
                    'drum': h.drum,
                    'position': h.position,
                    'velocity': h.velocity,
                    'accent': h.accent
                }
                for h in pattern.hits
            ],
            'tags': pattern.tags,
            'description': pattern.description
        }

    def save_preset(self, pattern: DrumPattern, filename: Optional[str] = None) -> Path:
        """Salva un preset su disco"""
        if filename is None:
            filename = f"{pattern.category}_{pattern.name.lower().replace(' ', '_')}.json"
        
        filepath = self.preset_dir / filename
        data = self._pattern_to_dict(pattern)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        print(f"[OK] Preset salvato: {filepath}")
        return filepath

    def get_preset(self, name: str) -> Optional[DrumPattern]:
        """Ottiene un preset per nome"""
        return self.presets.get(name)

    def get_presets_by_category(self, category: str) -> List[DrumPattern]:
        """Ottiene tutti i preset di una categoria"""
        names = self.categories.get(category, [])
        return [self.presets[n] for n in names if n in self.presets]

    def get_categories(self) -> List[str]:
        """Lista tutte le categorie"""
        return list(self.categories.keys())

    def list_presets(self) -> List[Dict[str, Any]]:
        """Lista tutti i preset con info base"""
        return [
            {
                'name': p.name,
                'category': p.category,
                'bpm': p.bpm,
                'time_signature': f"{p.time_signature.numerator}/{p.time_signature.denominator}",
                'feel': p.feel.value,
                'length_bars': p.length_bars,
                'tags': p.tags,
                'description': p.description
            }
            for p in self.presets.values()
        ]

    def search_presets(self, query: str) -> List[DrumPattern]:
        """Cerca preset per nome, categoria o tag"""
        query = query.lower()
        results = []
        for pattern in self.presets.values():
            if (query in pattern.name.lower() or 
                query in pattern.category.lower() or
                any(query in tag.lower() for tag in pattern.tags) or
                query in pattern.description.lower()):
                results.append(pattern)
        return results

    def add_custom_preset(self, pattern: DrumPattern):
        """Aggiunge un preset personalizzato"""
        self.presets[pattern.name] = pattern
        if pattern.category not in self.categories:
            self.categories[pattern.category] = []
        if pattern.name not in self.categories[pattern.category]:
            self.categories[pattern.category].append(pattern.name)


# ===============================
# FUNZIONI DI UTILITÀ PER CREAZIONE RAPIDA
# ===============================

def create_pattern_from_grid(
    name: str,
    category: str,
    grid: List[List[str]],  # [bar][beat] = drum names (comma separated)
    bpm: int = 120,
    time_signature: TimeSignature = TimeSignature.FOUR_FOUR,
    velocity: float = 1.0
) -> DrumPattern:
    """
    Crea un pattern da una griglia testuale.
    
    Esempio:
    grid = [
        ["kick,hihat", "hihat", "snare,hihat", "hihat"],  # Bar 1
        ["kick,hihat", "hihat", "snare,hihat", "hihat"],  # Bar 2
    ]
    """
    p = DrumPattern(
        name=name,
        category=category,
        bpm=bpm,
        time_signature=time_signature,
        length_bars=len(grid)
    )
    
    beats_per_bar = time_signature.beats_per_measure
    
    for bar_idx, bar in enumerate(grid):
        for beat_idx, cell in enumerate(bar):
            if beat_idx >= beats_per_bar:
                break
            position = bar_idx * beats_per_bar + beat_idx
            if cell:
                drums = [d.strip() for d in cell.split(',')]
                for drum in drums:
                    if drum:
                        p.add_hit(drum, position, velocity)
    
    return p


def create_euclidean_rhythm(
    name: str,
    category: str,
    steps: int,
    pulses: int,
    rotation: int = 0,
    drum: str = "kick",
    bpm: int = 120,
    length_bars: int = 1
) -> DrumPattern:
    """
    Crea un ritmo euclideo (distribuisce `pulses` colpi in `steps` slot il più uniformemente possibile).
    Usa l'algoritmo: posizioni = floor(i * steps / pulses) per i = 0..pulses-1
    Esempio: steps=16, pulses=5 -> [0, 3, 6, 9, 12] in 16th notes
    """
    # Algoritmo matematico standard per ritmi euclidei
    # positions = floor(i * steps / pulses) per i in 0..pulses-1
    positions = []
    for i in range(pulses):
        pos = int(i * steps / pulses)  # floor division
        if pos >= steps:
            pos = steps - 1
        positions.append(pos)
    
    # Ruota
    positions = positions[rotation:] + positions[:rotation]
    
    p = DrumPattern(
        name=name,
        category=category,
        bpm=bpm,
        time_signature=TimeSignature.FOUR_FOUR,
        length_bars=length_bars
    )
    
    beats_per_step = 4.0 / steps  # 16th notes in 4/4
    
    for bar in range(length_bars):
        for idx, pos in enumerate(positions):
            position = bar * 4.0 + pos * beats_per_step
            p.add_hit(drum, position, 1.0, True if idx == 0 else False)
    
    return p


# ===============================
# TEST E DEMO
# ===============================

if __name__ == "__main__":
    print("=" * 60)
    print("DRUM PRESETS - Demo")
    print("=" * 60)
    
    manager = PresetManager()
    
    print(f"\nCategorie disponibili: {manager.get_categories()}")
    print(f"Totale preset: {len(manager.presets)}")
    
    print("\n--- Preset per categoria ---")
    for cat in manager.get_categories():
        presets = manager.get_presets_by_category(cat)
        print(f"\n{cat.upper()} ({len(presets)} preset):")
        for p in presets:
            print(f"  - {p.name} ({p.bpm} BPM, {p.time_signature.numerator}/{p.time_signature.denominator}, {p.feel.value})")
    
    print("\n--- Test ricerca ---")
    results = manager.search_presets("swing")
    print(f"Risultati per 'swing': {[p.name for p in results]}")
    
    results = manager.search_presets("kick")
    print(f"Risultati per 'kick': {len(results)} preset")
    
    print("\n--- Test creazione pattern da griglia ---")
    grid = [
        ["kick,hihat", "hihat", "snare,hihat", "hihat"],
        ["kick,hihat", "hihat", "snare,hihat", "hihat"],
    ]
    custom = create_pattern_from_grid("My Rock", "custom", grid, bpm=130)
    print(f"Creato: {custom.name} - {len(custom.hits)} colpi")
    
    print("\n--- Test ritmo euclideo ---")
    euclid = create_euclidean_rhythm("Clave 3-2", "latin", 16, 5, 0, "kick")
    print(f"Euclideo 16/5: {[h.position for h in euclid.hits]}")
    
    print("\n--- Salvataggio preset custom ---")
    manager.save_preset(custom)
    manager.save_preset(euclid)
    
    print("\n[OK] Demo completato!")