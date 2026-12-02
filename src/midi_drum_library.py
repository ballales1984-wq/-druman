"""
Gestore MIDI Drum Patterns per DrumMan
Importa file MIDI di batteria, li analizza e permette di inviarli a REAPER/DAW
"""
import os
import mido
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from pathlib import Path
import time
from collections import defaultdict


# Mappa note MIDI General MIDI Drum Map
GM_DRUM_MAP = {
    35: 'kick',       # Acoustic Bass Drum
    36: 'kick',       # Bass Drum 1
    37: 'rim',        # Side Stick
    38: 'snare',      # Acoustic Snare
    39: 'clap',       # Hand Clap
    40: 'snare',      # Electric Snare
    41: 'tom1',       # Low Floor Tom
    42: 'hihat',      # Closed Hi-Hat
    43: 'tom1',       # High Floor Tom
    44: 'hihat',      # Pedal Hi-Hat
    45: 'tom2',       # Low Tom
    46: 'hihat',      # Open Hi-Hat
    47: 'tom2',       # Low-Mid Tom
    48: 'tom2',       # Hi-Mid Tom
    49: 'crash',      # Crash Cymbal 1
    50: 'tom1',       # High Tom
    51: 'ride',       # Ride Cymbal 1
    52: 'crash',      # Chinese Cymbal
    53: 'ride',       # Ride Bell
    54: 'hihat',      # Tambourine (map to hihat)
    55: 'crash',      # Splash Cymbal
    56: 'crash',      # Cowbell (map to crash)
    57: 'crash',      # Crash Cymbal 2
    58: 'hihat',      # Vibraslap
    59: 'ride',       # Ride Cymbal 2
    60: 'tom1',       # Hi Bongo
    61: 'tom2',       # Low Bongo
    62: 'hihat',      # Mute Hi Conga
    63: 'tom1',       # Open Hi Conga
    64: 'tom2',       # Low Conga
    65: 'tom1',       # High Timbale
    66: 'tom2',       # Low Timbale
    67: 'tom1',       # High Agogo
    68: 'tom2',       # Low Agogo
    69: 'hihat',      # Cabasa
    70: 'tom1',       # Maracas
    71: 'crash',      # Short Whistle
    72: 'crash',      # Long Whistle
    73: 'tom1',       # Short Guiro
    74: 'tom2',       # Long Guiro
    75: 'hihat',      # Claves
    76: 'crash',      # Hi Wood Block
    77: 'crash',      # Low Wood Block
    78: 'tom1',       # Mute Cuica
    79: 'tom2',       # Open Cuica
    80: 'hihat',      # Mute Triangle
    81: 'hihat',      # Open Triangle
}


@dataclass
class MidiDrumHit:
    """Singolo colpo di batteria da MIDI"""
    drum: str           # kick, snare, hihat, crash, tom1, tom2, ride, rim, clap
    time: float         # Tempo in secondi dall'inizio
    beat: float         # Tempo in beat (quarter notes)
    velocity: int       # Velocity MIDI 0-127
    channel: int        # Canale MIDI
    measure: int        # Misura (1-indexed)
    beat_in_measure: float  # Beat dentro la misura


@dataclass
class MidiDrumPattern:
    """Pattern di batteria estratto da file MIDI"""
    name: str
    source_file: str
    bpm: float = 120.0
    time_signature: Tuple[int, int] = (4, 4)  # numerator, denominator
    ticks_per_beat: int = 480
    length_measures: int = 0
    hits: List[MidiDrumHit] = field(default_factory=list)
    drum_counts: Dict[str, int] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        # Calcola statistiche
        self.drum_counts = defaultdict(int)
        for hit in self.hits:
            self.drum_counts[hit.drum] += 1
        self.drum_counts = dict(self.drum_counts)
        
        if self.hits:
            max_beat = max(h.beat for h in self.hits)
            self.length_measures = int(max_beat / self.time_signature[0]) + 1
    
    def get_hits_in_measure(self, measure: int) -> List[MidiDrumHit]:
        """Colpi in una specifica misura (1-indexed)"""
        start_beat = (measure - 1) * self.time_signature[0]
        end_beat = measure * self.time_signature[0]
        return [h for h in self.hits if start_beat <= h.beat < end_beat]
    
    def get_unique_drums(self) -> List[str]:
        """Lista strumenti usati nel pattern"""
        return sorted(set(h.drum for h in self.hits))
    
    def transpose_drums(self, mapping: Dict[str, str]):
        """Trasponi i suoni (es. rim -> snare)"""
        for hit in self.hits:
            if hit.drum in mapping:
                hit.drum = mapping[hit.drum]
        self.__post_init__()


class MidiDrumLibrary:
    """Libreria di pattern MIDI di batteria"""
    
    def __init__(self, library_dir: str = "midi_library"):
        self.library_dir = Path(library_dir)
        self.library_dir.mkdir(exist_ok=True)
        self.patterns: Dict[str, MidiDrumPattern] = {}
        self.categories: Dict[str, List[str]] = defaultdict(list)
        
        # Crea sottocartelle per categorie
        for cat in ['rock', 'funk', 'jazz', 'latin', 'metal', 'pop', 'blues', 
                    'reggae', 'hiphop', 'electronic', 'custom', 'imported']:
            (self.library_dir / cat).mkdir(exist_ok=True)
    
    def import_midi_file(self, filepath: str, category: str = 'imported', 
                         name: Optional[str] = None) -> Optional[MidiDrumPattern]:
        """
        Importa un file MIDI ed estrae il pattern di batteria
        
        Args:
            filepath: Percorso file MIDI
            category: Categoria per organizzazione
            name: Nome personalizzato (default: nome file)
            
        Returns:
            MidiDrumPattern o None se errore
        """
        try:
            mid = mido.MidiFile(filepath)
        except Exception as e:
            print(f"[ERRORE] Impossibile leggere {filepath}: {e}")
            return None
        
        if name is None:
            name = Path(filepath).stem
        
        # Analizza il MIDI
        pattern = self._parse_midi(mid, name, filepath)
        if not pattern or not pattern.hits:
            print(f"[WARN] Nessun colpo di batteria trovato in {filepath}")
            return None
        
        # Salva nella libreria
        pattern.metadata['category'] = category
        pattern.metadata['imported_at'] = time.time()
        self.patterns[name] = pattern
        self.categories[category].append(name)
        
        # Copia file nella libreria
        dest = self.library_dir / category / f"{name}.mid"
        try:
            import shutil
            shutil.copy2(filepath, dest)
            pattern.source_file = str(dest)
        except:
            pass
        
        print(f"[OK] Importato: {name} ({len(pattern.hits)} colpi, {pattern.length_measures} misure, {pattern.bpm:.0f} BPM)")
        return pattern
    
    def _parse_midi(self, mid: mido.MidiFile, name: str, filepath: str) -> MidiDrumPattern:
        """Estrae pattern di batteria da file MIDI"""
        pattern = MidiDrumPattern(
            name=name,
            source_file=filepath,
            ticks_per_beat=mid.ticks_per_beat
        )
        
        # Trova tempo e time signature
        current_tempo = 500000  # microsecondi per beat (120 BPM default)
        time_sig = (4, 4)
        
        # Per tracciare note_on pendenti (per durata)
        pending_notes = {}  # (note, channel) -> (time, velocity)
        
        # Processa tutti i track
        absolute_tick = 0
        
        for track_idx, track in enumerate(mid.tracks):
            track_tick = 0
            for msg in track:
                track_tick += msg.time
                absolute_tick = track_tick  # Per semplicità usiamo tempo per track
                
                if msg.type == 'set_tempo':
                    current_tempo = msg.tempo
                    pattern.bpm = 60000000 / current_tempo
                
                elif msg.type == 'time_signature':
                    time_sig = (msg.numerator, msg.denominator)
                    pattern.time_signature = time_sig
                
                elif msg.type == 'note_on' and msg.velocity > 0:
                    # Note on - inizia nota
                    key = (msg.note, msg.channel)
                    pending_notes[key] = (absolute_tick, msg.velocity)
                
                elif (msg.type == 'note_off' or 
                      (msg.type == 'note_on' and msg.velocity == 0)):
                    # Note off - finisce nota
                    key = (msg.note, msg.channel)
                    if key in pending_notes:
                        start_tick, velocity = pending_notes.pop(key)
                        
                        # Mappa nota a drum
                        drum = GM_DRUM_MAP.get(msg.note, 'unknown')
                        if drum == 'unknown':
                            continue
                        
                        # Calcola tempo in beat
                        beat = start_tick / mid.ticks_per_beat
                        measure = int(beat / time_sig[0]) + 1
                        beat_in_measure = beat % time_sig[0]
                        
                        # Calcola tempo in secondi
                        sec_per_tick = current_tempo / 1000000 / mid.ticks_per_beat
                        time_sec = start_tick * sec_per_tick
                        
                        hit = MidiDrumHit(
                            drum=drum,
                            time=time_sec,
                            beat=beat,
                            velocity=velocity,
                            channel=msg.channel,
                            measure=measure,
                            beat_in_measure=beat_in_measure
                        )
                        pattern.hits.append(hit)
        
        # Gestisci note senza note_off (durata default)
        for (note, channel), (start_tick, velocity) in pending_notes.items():
            drum = GM_DRUM_MAP.get(note, 'unknown')
            if drum == 'unknown':
                continue
            
            beat = start_tick / mid.ticks_per_beat
            measure = int(beat / time_sig[0]) + 1
            beat_in_measure = beat % time_sig[0]
            sec_per_tick = current_tempo / 1000000 / mid.ticks_per_beat
            time_sec = start_tick * sec_per_tick
            
            hit = MidiDrumHit(
                drum=drum,
                time=time_sec,
                beat=beat,
                velocity=velocity,
                channel=channel,
                measure=measure,
                beat_in_measure=beat_in_measure
            )
            pattern.hits.append(hit)
        
        # Ordina per tempo
        pattern.hits.sort(key=lambda h: h.beat)
        pattern.__post_init__()
        
        return pattern
    
    def import_directory(self, directory: str, category: str = 'imported') -> int:
        """Importa tutti i file MIDI in una directory"""
        count = 0
        for ext in ['.mid', '.midi', '.MID', '.MIDI']:
            for filepath in Path(directory).glob(f'*{ext}'):
                if self.import_midi_file(str(filepath), category):
                    count += 1
        return count
    
    def get_pattern(self, name: str) -> Optional[MidiDrumPattern]:
        return self.patterns.get(name)
    
    def get_patterns_by_category(self, category: str) -> List[MidiDrumPattern]:
        names = self.categories.get(category, [])
        return [self.patterns[n] for n in names if n in self.patterns]
    
    def get_categories(self) -> List[str]:
        return list(self.categories.keys())
    
    def list_patterns(self) -> List[Dict]:
        return [
            {
                'name': p.name,
                'category': p.metadata.get('category', 'unknown'),
                'bpm': p.bpm,
                'time_signature': f"{p.time_signature[0]}/{p.time_signature[1]}",
                'measures': p.length_measures,
                'hits': len(p.hits),
                'drums': p.get_unique_drums(),
                'source': p.source_file
            }
            for p in self.patterns.values()
        ]
    
    def search(self, query: str) -> List[MidiDrumPattern]:
        query = query.lower()
        results = []
        for p in self.patterns.values():
            if (query in p.name.lower() or 
                query in p.metadata.get('category', '').lower() or
                any(query in d.lower() for d in p.get_unique_drums())):
                results.append(p)
        return results
    
    def export_to_reaper(self, pattern_name: str, reaper_connector, 
                         start_measure: int = 1, loop: bool = False) -> bool:
        """
        Esporta pattern a REAPER via MIDI/OSC
        Invia i colpi in tempo reale o li scrive su traccia MIDI
        """
        pattern = self.get_pattern(pattern_name)
        if not pattern:
            return False
        
        # Se ReaperConnector ha metodo per scrivere su traccia, usa quello
        # Altrimenti invia in tempo reale
        if hasattr(reaper_connector, 'write_midi_pattern'):
            return reaper_connector.write_midi_pattern(pattern)
        
        # Fallback: invia in tempo reale (serve player)
        return False
    
    def create_midi_file(self, pattern_name: str, output_path: str) -> bool:
        """Crea un file MIDI standard dal pattern"""
        pattern = self.get_pattern(pattern_name)
        if not pattern:
            return False
        
        mid = mido.MidiFile(ticks_per_beat=pattern.ticks_per_beat)
        track = mido.MidiTrack()
        mid.tracks.append(track)
        
        # Meta messages
        track.append(mido.MetaMessage('set_tempo', tempo=int(60000000 / pattern.bpm), time=0))
        track.append(mido.MetaMessage('time_signature', 
                                      numerator=pattern.time_signature[0],
                                      denominator=pattern.time_signature[1], time=0))
        track.append(mido.MetaMessage('track_name', name=pattern.name, time=0))
        
        # Inverse map drum -> MIDI note
        drum_to_note = {}
        for note, drum in GM_DRUM_MAP.items():
            if drum not in drum_to_note:
                drum_to_note[drum] = note
        
        # Scrivi note
        last_tick = 0
        for hit in pattern.hits:
            note = drum_to_note.get(hit.drum, 36)  # Default kick
            tick = int(hit.beat * pattern.ticks_per_beat)
            delta = tick - last_tick
            
            # Note on
            track.append(mido.Message('note_on', channel=9, note=note, 
                                     velocity=hit.velocity, time=delta))
            # Note off (breve durata per percussioni)
            track.append(mido.Message('note_off', channel=9, note=note, 
                                     velocity=0, time=10))
            last_tick = tick
        
        track.append(mido.MetaMessage('end_of_track', time=0))
        
        try:
            mid.save(output_path)
            return True
        except Exception as e:
            print(f"[ERRORE] Salvataggio MIDI: {e}")
            return False


class MidiPatternPlayer:
    """Player per pattern MIDI - invia a REAPER in tempo reale"""
    
    def __init__(self, reaper_connector=None, drum_machine=None):
        self.reaper_connector = reaper_connector
        self.drum_machine = drum_machine
        self.current_pattern: Optional[MidiDrumPattern] = None
        self.is_playing = False
        self.loop = True
        self.start_time = 0.0
        self.hit_index = 0
        
        # Callback
        self.on_hit_callback = None
        self.on_measure_callback = None
        self.on_end_callback = None
    
    def load_pattern(self, pattern: MidiDrumPattern):
        self.current_pattern = pattern
        self.hit_index = 0
    
    def play(self, loop: bool = True):
        if not self.current_pattern:
            return False
        self.loop = loop
        self.is_playing = True
        self.start_time = time.time()
        self.hit_index = 0
        return True
    
    def stop(self):
        self.is_playing = False
    
    def update(self) -> bool:
        """Aggiorna player - chiamare ogni frame. Returns True se pattern finito."""
        if not self.is_playing or not self.current_pattern:
            return False
        
        pattern = self.current_pattern
        elapsed = time.time() - self.start_time
        current_beat = elapsed * (pattern.bpm / 60.0)
        
        # Processa colpi che devono suonare ora
        tolerance = 0.02  # 20ms tolerance
        
        while (self.hit_index < len(pattern.hits) and 
               pattern.hits[self.hit_index].beat <= current_beat + tolerance):
            hit = pattern.hits[self.hit_index]
            
            # Suona localmente
            if self.drum_machine:
                vel = hit.velocity / 127.0
                self.drum_machine.play_sound(hit.drum, vel)
            
            # Invia a REAPER
            if self.reaper_connector and self.reaper_connector.enabled:
                vel = hit.velocity / 127.0
                self.reaper_connector.send_trigger(hit.drum, vel)
            
            # Callback
            if self.on_hit_callback:
                self.on_hit_callback(hit)
            
            self.hit_index += 1
        
        # Controlla cambio misura
        current_measure = int(current_beat / pattern.time_signature[0]) + 1
        if hasattr(self, '_last_measure'):
            if current_measure != self._last_measure and self.on_measure_callback:
                self.on_measure_callback(current_measure, pattern)
        self._last_measure = current_measure
        
        # Controlla fine pattern
        if self.hit_index >= len(pattern.hits):
            if self.loop:
                self.start_time = time.time()
                self.hit_index = 0
                self._last_measure = 1
                if self.on_end_callback:
                    self.on_end_callback(pattern)
            else:
                self.is_playing = False
                if self.on_end_callback:
                    self.on_end_callback(pattern)
                return True
        
        return False
    
    def get_progress(self) -> float:
        if not self.current_pattern or not self.is_playing:
            return 0.0
        elapsed = time.time() - self.start_time
        total_sec = self.current_pattern.length_measures * (60.0 / self.current_pattern.bpm) * self.current_pattern.time_signature[0]
        return min(1.0, elapsed / total_sec) if total_sec > 0 else 0.0


# ===============================
# FUNZIONI DI UTILITÀ
# ===============================

def create_drum_midi_from_grid(name: str, grid: List[List[str]], 
                                bpm: int = 120, output_path: str = None) -> MidiDrumPattern:
    """
    Crea pattern MIDI da griglia testuale.
    grid[bar][beat] = "kick,snare" ecc.
    """
    from src.drum_presets import DrumPattern, DrumHit, TimeSignature
    
    # Usa DrumPattern per creare, poi converti
    p = DrumPattern(name=name, category='custom', bpm=bpm, time_signature=TimeSignature.FOUR_FOUR)
    
    for bar_idx, bar in enumerate(grid):
        for beat_idx, cell in enumerate(bar):
            if cell:
                drums = [d.strip() for d in cell.split(',')]
                position = bar_idx * 4 + beat_idx
                for drum in drums:
                    if drum:
                        p.add_hit(drum, position, 1.0)
    
    # Converti a MidiDrumPattern
    midi_pattern = MidiDrumPattern(
        name=name,
        source_file='',
        bpm=bpm,
        time_signature=(4, 4),
        ticks_per_beat=480
    )
    
    for hit in p.hits:
        midi_hit = MidiDrumHit(
            drum=hit.drum,
            time=hit.position * (60.0 / bpm),
            beat=hit.position,
            velocity=int(hit.velocity * 127),
            channel=9,
            measure=int(hit.position / 4) + 1,
            beat_in_measure=hit.position % 4
        )
        midi_pattern.hits.append(midi_hit)
    
    midi_pattern.__post_init__()
    
    if output_path:
        library = MidiDrumLibrary()
        library.create_midi_file(name, output_path)
    
    return midi_pattern


# ===============================
# TEST
# ===============================

if __name__ == "__main__":
    print("=" * 60)
    print("MIDI DRUM LIBRARY - Test")
    print("=" * 60)
    
    # Test creazione da griglia
    print("\n1. Test creazione da griglia...")
    grid = [
        ["kick,hihat", "hihat", "snare,hihat", "hihat"],
        ["kick,hihat", "hihat", "snare,hihat", "hihat"],
    ]
    pattern = create_drum_midi_from_grid("Test Rock", grid, bpm=120)
    print(f"   Creato: {pattern.name} - {len(pattern.hits)} colpi")
    print(f"   BPM: {pattern.bpm}, Misure: {pattern.length_measures}")
    print(f"   Strumenti: {pattern.get_unique_drums()}")
    
    # Test libreria
    print("\n2. Test libreria...")
    lib = MidiDrumLibrary("test_midi_lib")
    lib.patterns["Test Rock"] = pattern
    lib.categories['custom'].append("Test Rock")
    
    print(f"   Pattern in libreria: {len(lib.patterns)}")
    
    # Test export MIDI
    print("\n3. Test export MIDI...")
    success = lib.create_midi_file("Test Rock", "test_output.mid")
    print(f"   Export: {'OK' if success else 'FAIL'}")
    
    # Test import (rileggi il file creato)
    print("\n4. Test import MIDI...")
    imported = lib.import_midi_file("test_output.mid", "custom", "Reimported")
    if imported:
        print(f"   Re-importato: {imported.name} - {len(imported.hits)} colpi")
    
    print("\n[OK] Test completati!")