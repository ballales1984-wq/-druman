"""
DrumMan - Virtual Drum Machine con Motion Tracking
Entry point principale dell'applicazione - Versione Completa

Copyright (c) 2024 Alessio Ballini
Email: ballales1984@gmail.com
"""

import sys
import os
import time
import numpy as np


# Lazy imports - verificano dipendenze all'avvio
def check_dependencies():
    """Verifica dipendenze e mostra errori chiari"""
    missing = []

    try:
        import pygame
    except ImportError:
        missing.append("pygame")

    try:
        import cv2
    except ImportError:
        missing.append("opencv-python (cv2)")

    try:
        import mediapipe
    except ImportError:
        missing.append("mediapipe")

    if missing:
        print("❌ Dipendenze mancanti:")
        for dep in missing:
            print(f"   - {dep}")
        print("\nInstalla con: pip install pygame opencv-python mediapipe")
        return False
    return True


# Verifica dipendenze prima di procedere
if not check_dependencies():
    sys.exit(1)

# Ora importa i moduli pesanti
import pygame
from src.motion_tracker import MotionTracker
from src.drum_machine import DrumMachine
from src.virtual_environment import VirtualEnvironment
from src.video_overlay import VideoOverlay
from src.beatbox_detector import BeatboxDetector
from src.height_detector import HeightDetector
from src.pad_calibrator import PadCalibrator
from src.zone_detector import ZoneDetector
from src.calibration import CalibrationSystem
from src.ui_menu import UIMenu
from src.reaper_connector import ReaperConnector, ConnectionType
from src.drum_presets import PresetManager, PatternPlayer, DrumPattern, TimeSignature, Feel
from src.midi_drum_library import MidiDrumLibrary, MidiPatternPlayer

# Audio engine - try FluidSynth first, fallback to drum_machine
USE_FLUIDSYNTH = True
audio_engine = None
try:
    from src.fluidsynth_engine import FluidSynthEngine

    audio_engine = FluidSynthEngine()

    # Try to download SoundFont if not present
    soundfont_path = "sounds/drums.sf2"
    if not os.path.exists(soundfont_path):
        print("[INFO] Cerco SoundFont...")
        soundfont_path = audio_engine.download_soundfont() or soundfont_path

    audio_engine.config.soundfont_path = (
        soundfont_path if os.path.exists(soundfont_path) else None
    )

    if audio_engine.initialize():
        print("[OK] FluidSynth attivo")
    else:
        audio_engine = None
except ImportError:
    pass

# Fallback to drum_machine if no FluidSynth
if audio_engine is None:
    print("[INFO] Uso DrumMachine standard")
from src.config import (
    CAMERA_INDEX,
    CAMERA_WIDTH,
    CAMERA_HEIGHT,
    WINDOW_WIDTH,
    WINDOW_HEIGHT,
    REAPER_ENABLED,
    REAPER_CONNECTION_TYPE,
    REAPER_MIDI_PORT,
    REAPER_OSC_HOST,
    REAPER_OSC_PORT,
    USE_SOUND_LIBRARY,
    SOUND_LIBRARY_PATH,
    USE_VIDEO_OVERLAY,
    BEATBOX_MODE,
)


def main():
    """Funzione principale"""
    print("=" * 60)
    print("DrumMan - Virtual Drum Machine")
    print("Versione Completa con Funzionalità Avanzate")
    print("=" * 60)
    print("\nInizializzazione...")

    # Inizializza i componenti
    motion_tracker = MotionTracker(
        camera_index=CAMERA_INDEX, width=CAMERA_WIDTH, height=CAMERA_HEIGHT
    )

    drum_machine = DrumMachine(
        use_sound_library=USE_SOUND_LIBRARY, library_path=SOUND_LIBRARY_PATH
    )

    # Inizializza visualizzazione (video overlay o 3D)
    if USE_VIDEO_OVERLAY:
        # Usa video overlay (video live con rettangoli verdi)
        pygame.init()
        screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        pygame.display.set_caption("DrumMan - Video Overlay Mode")
        video_overlay = VideoOverlay(screen, CAMERA_WIDTH, CAMERA_HEIGHT)
        virtual_env = None  # Non usato in modalità video
    else:
        # Usa ambiente 3D tradizionale
        virtual_env = VirtualEnvironment(width=WINDOW_WIDTH, height=WINDOW_HEIGHT)
        video_overlay = None
        screen = virtual_env.screen

    zone_detector = ZoneDetector()
    calibration_system = CalibrationSystem(motion_tracker)

    # Sistema di rilevamento altezza automatico (DISABILITATO per configurazione batterista seduto)
    height_detector = None  # Non necessario per configurazione sinistra/destra
    auto_calibration_active = False

    # Calibratore interattivo per pad
    pad_calibrator = PadCalibrator(screen, CAMERA_WIDTH, CAMERA_HEIGHT)

    ui_menu = UIMenu(screen)

    # Inizializza Reaper Connector (opzionale) - PRIMA di beatbox
    reaper_connector = None
    if REAPER_ENABLED:
        try:
            connection_type_map = {
                "midi": ConnectionType.MIDI,
                "osc": ConnectionType.OSC,
                "both": ConnectionType.BOTH,
            }
            conn_type = connection_type_map.get(
                REAPER_CONNECTION_TYPE, ConnectionType.MIDI
            )

            reaper_connector = ReaperConnector(
                connection_type=conn_type,
                midi_port=REAPER_MIDI_PORT,
                osc_host=REAPER_OSC_HOST,
                osc_port=REAPER_OSC_PORT,
            )

            if reaper_connector.enable():
                print("✓ Reaper Connector abilitato")
            else:
                print("⚠️  Reaper Connector non disponibile (verifica MIDI/OSC)")
                reaper_connector = None
        except Exception as e:
            print(f"[WARN] Errore inizializzazione Reaper: {e}")
            reaper_connector = None

    # Inizializza beatbox detector se abilitato (DOPO reaper_connector)
    beatbox_detector = None
    if BEATBOX_MODE:

        def beatbox_callback(drum_name, intensity):
            """Callback quando rileva un suono beatbox"""
            # FluidSynth if available
            if audio_engine:
                audio_engine.play(drum_name, intensity)
            # Fallback drum_machine
            drum_machine.play_sound(drum_name, intensity)
            if reaper_connector and reaper_connector.enabled:
                reaper_connector.send_trigger(drum_name, intensity)
            if video_overlay:
                video_overlay.set_active_pad(drum_name, True, intensity)

        beatbox_detector = BeatboxDetector(callback=beatbox_callback)
        beatbox_detector.start_recording()
        print("[OK] Modalità Beatbox attivata")

    # Inizializza Preset Manager e Pattern Player
    preset_manager = PresetManager()
    pattern_player = PatternPlayer(drum_machine=drum_machine, reaper_connector=reaper_connector)
    
    # Inizializza MIDI Drum Library e Player
    midi_library = MidiDrumLibrary("midi_library")
    midi_player = MidiPatternPlayer(reaper_connector=reaper_connector, drum_machine=drum_machine)
    
    # Carica pattern MIDI esistenti dalla libreria
    print(f"[OK] MIDI Library: {len(midi_library.patterns)} pattern in {len(midi_library.categories)} categorie")
    
    # Carica un pattern di default se disponibile
    default_pattern = preset_manager.get_preset("Rock Basic")
    if default_pattern:
        pattern_player.load_pattern(default_pattern)
        print(f"[OK] Pattern caricato: {default_pattern.name}")

    # Configura callback per il menu
    ui_menu.register_callback(
        "toggle_metronome",
        lambda enabled: drum_machine.set_metronome(
            enabled, ui_menu.settings["metronome_bpm"]
        ),
    )
    ui_menu.register_callback(
        "set_metronome_bpm",
        lambda bpm: drum_machine.set_metronome(
            ui_menu.settings["metronome_enabled"], bpm
        ),
    )
    ui_menu.register_callback(
        "set_master_volume", lambda vol: drum_machine.set_master_volume(vol)
    )
    ui_menu.register_callback(
        "start_calibration", lambda: calibration_system.calibrate()
    )

    # Inizializza la videocamera
    print("Inizializzazione videocamera...")
    if not motion_tracker.initialize_camera():
        print("ERRORE: Impossibile aprire la videocamera!")
        print(
            "Assicurati che la videocamera sia collegata e non utilizzata da altre applicazioni."
        )
        return

    print("[OK] Videocamera inizializzata")
    print("[OK] Drum Machine pronta")
    if USE_VIDEO_OVERLAY:
        print("[OK] Video Overlay Mode attivo")
    else:
        print("[OK] Ambiente virtuale 3D pronto")
    print("[OK] Sistema di calibrazione pronto")
    print("[OK] Menu UI pronto")
    if reaper_connector and reaper_connector.enabled:
        print("[OK] Reaper Connector attivo")
    if BEATBOX_MODE:
        print("[OK] Modalità Beatbox attiva - Canta i suoni della batteria!")

    print("\n" + "=" * 60)
    print("CONTROLLI:")
    print("  TAB     - Apri/Chiudi Menu")
    print("  ESC     - Esci dall'applicazione")
    print("  C       - Calibrazione Pad (click sui pad)")
    print("  M       - Metronomo (nel menu)")
    print("  V       - Volume (nel menu)")
    print("")
    print("  PATTERN PRESETS (built-in):")
    print("  SPAZIO  - Play/Pausa pattern")
    print("  P       - Prossimo pattern")
    print("  O       - Pattern precedente")
    print("  L       - Toggle Loop")
    print("  [ / ]   - BPM -5 / +5")
    print("")
    print("  MIDI LIBRARY (file MIDI importati):")
    print("  I       - Importa file MIDI (apre dialogo)")
    print("  SHIFT+SPAZIO - Play/Pausa pattern MIDI")
    print("  N       - Prossimo pattern MIDI")
    print("  B       - Pattern MIDI precedente")
    print("  K       - Toggle Loop MIDI")
    print("  , / .   - BPM -5 / +5 MIDI")
    print("  E       - Export pattern MIDI a file")
    print("=" * 60)
    print("\nAvvio applicazione...\n")

    # Loop principale
    running = True
    frame_count = 0
    last_fps_time = time.time()
    current_fps = 0.0
    calibration_requested = False

    # Stato per migliorare il tracking
    use_calibration = False

    try:
        while running:
            # Controlla eventi
            if virtual_env:
                continue_running, key_pressed = virtual_env.check_events()
            else:
                # Gestione eventi per video overlay
                continue_running = True
                key_pressed = None
                # FIX: raccogli tutti gli eventi una volta sola
                all_events = pygame.event.get()
                for event in all_events:
                    if event.type == pygame.QUIT:
                        continue_running = False
                        break
                    elif event.type == pygame.KEYDOWN:
                        key_pressed = event.key
                        if event.key == pygame.K_ESCAPE:
                            continue_running = False
                            break

            if not continue_running:
                break

            # Gestisci eventi mouse per calibrazione (usa gli stessi eventi)
            if pad_calibrator.is_calibrating():
                for event in all_events:  # Riutilizza gli eventi già raccolti
                    if event.type == pygame.MOUSEBUTTONDOWN:
                        pad_calibrator.handle_mouse_down(event.pos, event.button)
                    elif event.type == pygame.MOUSEBUTTONUP:
                        pad_calibrator.handle_mouse_up()
                    elif event.type == pygame.MOUSEMOTION:
                        pad_calibrator.handle_mouse_motion(event.pos)

            # Gestisci input tastiera
            if key_pressed is not None:
                if key_pressed == pygame.K_TAB:
                    ui_menu.toggle_menu()
                elif key_pressed == pygame.K_c:
                    # Tasto C per calibrazione pad
                    if not pad_calibrator.is_calibrating():
                        pad_calibrator.start_calibration()
                        print(
                            "[INFO] Modalità calibrazione attivata - Premi C di nuovo per uscire"
                        )
                    else:
                        pad_calibrator.stop_calibration()
                elif pad_calibrator.is_calibrating():
                    # Se sta calibrando, gestisci input calibrazione
                    pad_calibrator.handle_key(key_pressed)
                elif not ui_menu.is_active():
                    # Solo se il menu non è attivo
                    if key_pressed == pygame.K_SPACE:
                        # SPACE: Play/Pause pattern
                        if pattern_player.is_playing:
                            pattern_player.stop()
                            print("[PAUSE] Pattern fermato")
                        else:
                            pattern_player.play(loop=True)
                            print(f"[PLAY] Pattern: {pattern_player.current_pattern.name if pattern_player.current_pattern else 'Nessuno'}")
                    elif key_pressed == pygame.K_p:
                        # P: Prossimo pattern
                        presets = preset_manager.list_presets()
                        if presets:
                            current_idx = 0
                            if pattern_player.current_pattern:
                                for i, p in enumerate(presets):
                                    if p['name'] == pattern_player.current_pattern.name:
                                        current_idx = i
                                        break
                            next_idx = (current_idx + 1) % len(presets)
                            next_pattern = preset_manager.get_preset(presets[next_idx]['name'])
                            if next_pattern:
                                pattern_player.load_pattern(next_pattern)
                                if pattern_player.is_playing:
                                    pattern_player.play(loop=True)
                                print(f"[NEXT] Pattern: {next_pattern.name} ({next_pattern.category})")
                    elif key_pressed == pygame.K_o:
                        # O: Pattern precedente
                        presets = preset_manager.list_presets()
                        if presets:
                            current_idx = 0
                            if pattern_player.current_pattern:
                                for i, p in enumerate(presets):
                                    if p['name'] == pattern_player.current_pattern.name:
                                        current_idx = i
                                        break
                            prev_idx = (current_idx - 1) % len(presets)
                            prev_pattern = preset_manager.get_preset(presets[prev_idx]['name'])
                            if prev_pattern:
                                pattern_player.load_pattern(prev_pattern)
                                if pattern_player.is_playing:
                                    pattern_player.play(loop=True)
                                print(f"[PREV] Pattern: {prev_pattern.name} ({prev_pattern.category})")
                    elif key_pressed == pygame.K_l:
                        # L: Toggle loop
                        pattern_player.loop = not pattern_player.loop
                        print(f"[LOOP] {'Attivo' if pattern_player.loop else 'Disattivo'}")
                    elif key_pressed == pygame.K_LEFTBRACKET:
                        # [: BPM -5
                        if pattern_player.current_pattern:
                            new_bpm = max(40, pattern_player.current_pattern.bpm - 5)
                            pattern_player.set_bpm(new_bpm)
                            print(f"[BPM] {new_bpm}")
                    elif key_pressed == pygame.K_RIGHTBRACKET:
                        # ]: BPM +5
                        if pattern_player.current_pattern:
                            new_bpm = min(300, pattern_player.current_pattern.bpm + 5)
                            pattern_player.set_bpm(new_bpm)
                            print(f"[BPM] {new_bpm}")
                    # === MIDI LIBRARY CONTROLS ===
                    elif key_pressed == pygame.K_i:
                        # I: Importa file MIDI da directory
                        import tkinter as tk
                        from tkinter import filedialog
                        root = tk.Tk()
                        root.withdraw()
                        filepath = filedialog.askopenfilename(
                            title="Seleziona file MIDI",
                            filetypes=[("MIDI files", "*.mid *.midi *.MID *.MIDI"), ("All files", "*.*")]
                        )
                        root.destroy()
                        if filepath:
                            pattern = midi_library.import_midi_file(filepath, 'imported')
                            if pattern:
                                midi_player.load_pattern(pattern)
                                print(f"[MIDI] Importato: {pattern.name} ({len(pattern.hits)} colpi)")
                    elif key_pressed == pygame.K_n:
                        # N: Prossimo pattern MIDI
                        midi_patterns = midi_library.list_patterns()
                        if midi_patterns:
                            current_idx = 0
                            if midi_player.current_pattern:
                                for i, p in enumerate(midi_patterns):
                                    if p['name'] == midi_player.current_pattern.name:
                                        current_idx = i
                                        break
                            next_idx = (current_idx + 1) % len(midi_patterns)
                            next_pattern = midi_library.get_pattern(midi_patterns[next_idx]['name'])
                            if next_pattern:
                                midi_player.load_pattern(next_pattern)
                                if midi_player.is_playing:
                                    midi_player.play(loop=True)
                                print(f"[MIDI NEXT] {next_pattern.name} ({midi_patterns[next_idx]['category']})")
                    elif key_pressed == pygame.K_b:
                        # B: Pattern MIDI precedente
                        midi_patterns = midi_library.list_patterns()
                        if midi_patterns:
                            current_idx = 0
                            if midi_player.current_pattern:
                                for i, p in enumerate(midi_patterns):
                                    if p['name'] == midi_player.current_pattern.name:
                                        current_idx = i
                                        break
                            prev_idx = (current_idx - 1) % len(midi_patterns)
                            prev_pattern = midi_library.get_pattern(midi_patterns[prev_idx]['name'])
                            if prev_pattern:
                                midi_player.load_pattern(prev_pattern)
                                if midi_player.is_playing:
                                    midi_player.play(loop=True)
                                print(f"[MIDI PREV] {prev_pattern.name} ({midi_patterns[prev_idx]['category']})")
                    elif key_pressed == pygame.K_k:
                        # K: Toggle loop MIDI
                        midi_player.loop = not midi_player.loop
                        print(f"[MIDI LOOP] {'Attivo' if midi_player.loop else 'Disattivo'}")
                    elif (key_pressed == pygame.K_SPACE and 
                          pygame.key.get_mods() & pygame.KMOD_SHIFT):
                        # SHIFT+SPACE: Play/Pausa pattern MIDI
                        if midi_player.is_playing:
                            midi_player.stop()
                            print("[MIDI PAUSE] Pattern MIDI fermato")
                        else:
                            midi_player.play(loop=True)
                            print(f"[MIDI PLAY] {midi_player.current_pattern.name if midi_player.current_pattern else 'Nessuno'}")
                    elif key_pressed == pygame.K_COMMA:
                        # ,: BPM -5 MIDI
                        if midi_player.current_pattern:
                            new_bpm = max(40, midi_player.current_pattern.bpm - 5)
                            midi_player.current_pattern.bpm = new_bpm
                            print(f"[MIDI BPM] {new_bpm}")
                    elif key_pressed == pygame.K_PERIOD:
                        # .: BPM +5 MIDI
                        if midi_player.current_pattern:
                            new_bpm = min(300, midi_player.current_pattern.bpm + 5)
                            midi_player.current_pattern.bpm = new_bpm
                            print(f"[MIDI BPM] {new_bpm}")
                    elif key_pressed == pygame.K_e:
                        # E: Export pattern MIDI corrente a file
                        if midi_player.current_pattern:
                            import tkinter as tk
                            from tkinter import filedialog
                            root = tk.Tk()
                            root.withdraw()
                            filepath = filedialog.asksaveasfilename(
                                title="Salva pattern MIDI",
                                defaultextension=".mid",
                                filetypes=[("MIDI files", "*.mid"), ("All files", "*.*")]
                            )
                            root.destroy()
                            if filepath:
                                if midi_library.create_midi_file(midi_player.current_pattern.name, filepath):
                                    print(f"[MIDI] Esportato: {filepath}")
                                else:
                                    print("[MIDI] Errore esportazione")
                else:
                    # Gestisci input nel menu
                    ui_menu.handle_key(key_pressed)

            # Aggiorna metronomo
            drum_machine.update_metronome()

            # Aggiorna pattern player (preset ritmici)
            pattern_player.update()

            # Aggiorna MIDI pattern player (file MIDI importati)
            midi_player.update()

            # Ottieni frame dalla videocamera (solo se non in modalità beatbox)
            frame = None
            pose_data = None

            if not BEATBOX_MODE:
                frame = motion_tracker.get_frame()
                if frame is None:
                    continue

                # Rileva la posa
                pose_data = motion_tracker.detect_pose(frame)

                # Calibrazione automatica altezza (DISABILITATA per configurazione batterista seduto)
            elif USE_VIDEO_OVERLAY and video_overlay:
                # In modalità beatbox, mostra solo video senza tracking
                frame = motion_tracker.get_frame()
                if frame is not None:
                    video_overlay.clear()
                    video_overlay.update_frame(frame)
                    video_overlay.draw_all_pads(None, None)
                    stats = (
                        beatbox_detector.get_statistics() if beatbox_detector else {}
                    )
                    # Combina info preset pattern + MIDI pattern
                    preset_name = pattern_player.current_pattern.name if pattern_player.current_pattern else 'Nessuno'
                    preset_bpm = pattern_player.current_pattern.bpm if pattern_player.current_pattern else 0
                    preset_progress = pattern_player.get_progress()
                    preset_playing = pattern_player.is_playing
                    
                    midi_name = midi_player.current_pattern.name if midi_player.current_pattern else 'Nessuno'
                    midi_bpm = midi_player.current_pattern.bpm if midi_player.current_pattern else 0
                    midi_progress = midi_player.get_progress()
                    midi_playing = midi_player.is_playing
                    
                    # Mostra quello attivo, o preset se entrambi fermi
                    if midi_playing:
                        active_name, active_bpm, active_progress, active_playing = midi_name, midi_bpm, midi_progress, midi_playing
                        source = "MIDI"
                    elif preset_playing:
                        active_name, active_bpm, active_progress, active_playing = preset_name, preset_bpm, preset_progress, preset_playing
                        source = "PRESET"
                    else:
                        active_name, active_bpm, active_progress, active_playing = preset_name, preset_bpm, preset_progress, preset_playing
                        source = "PRESET"
                    
                    video_overlay.draw_info(
                        current_fps, stats.get("total_detections", 0),
                        pattern_info={
                            'name': active_name,
                            'bpm': active_bpm,
                            'progress': active_progress,
                            'playing': active_playing,
                            'source': source
                        }
                    )
                    pygame.display.flip()

            active_zones = set()

            if pose_data is not None:
                key_points = pose_data["key_points"]

                # Applica calibrazione se disponibile
                if use_calibration and calibration_system.calibration_complete:
                    normalized_key_points = {}
                    for point_name, point_3d in key_points.items():
                        point_type = (
                            "wrist"
                            if "wrist" in point_name
                            else ("ankle" if "ankle" in point_name else "nose")
                        )
                        normalized_key_points[point_name] = (
                            calibration_system.normalize_position(point_3d, point_type)
                        )
                    key_points = normalized_key_points

                # Calcola velocità per tutte le articolazioni
                # FIX: usa un timestamp comune per evitare dt quasi zero
                current_time = time.time()

                # Prima calcola tutte le velocità con lo stesso dt
                velocities = {}
                for limb in [
                    "left_wrist",
                    "right_wrist",
                    "left_knee",
                    "right_knee",
                    "left_ankle",
                    "right_ankle",
                ]:
                    if limb in key_points and limb in motion_tracker.last_positions:
                        dt = current_time - motion_tracker.last_time
                        if dt > 0:
                            velocities[limb] = motion_tracker.calculate_velocity(
                                key_points[limb],
                                motion_tracker.last_positions[limb],
                                dt,
                            )
                        else:
                            velocities[limb] = 0.0
                    else:
                        velocities[limb] = 0.0
                    motion_tracker.last_positions[limb] = key_points[limb]

                # Aggiorna timestamp alla fine
                motion_tracker.last_time = current_time

                # Rileva i colpi
                hit_zones = zone_detector.detect_hits(key_points, velocities)

                # Suona i suoni per le zone colpite
                for zone_name in hit_zones:
                    # Calcola la velocità relativa per l'intensità
                    velocity = 1.0

                    # Trova quale articolazione ha colpito
                    if zone_name == "kick":
                        # Per il kick, usa la velocità della caviglia
                        for foot in ["left_ankle", "right_ankle"]:
                            if foot in key_points:
                                velocity = zone_detector.get_zone_velocity(
                                    key_points[foot],
                                    zone_detector.drum_zones.get(zone_name, {}),
                                )
                                # Combina con velocità di movimento
                                velocity = max(velocity, velocities.get(foot, 0) * 0.5)
                                break
                    else:
                        # Per gli altri, usa la velocità del polso
                        for hand in ["left_wrist", "right_wrist"]:
                            if hand in key_points:
                                dist = zone_detector.distance_to_zone(
                                    key_points[hand],
                                    zone_detector.drum_zones.get(zone_name, {}).get(
                                        "center", np.array([0.5, 0.5, 0])
                                    ),
                                )
                                if dist <= zone_detector.drum_zones.get(
                                    zone_name, {}
                                ).get("trigger_distance", 0.2):
                                    velocity = zone_detector.get_zone_velocity(
                                        key_points[hand],
                                        zone_detector.drum_zones.get(zone_name, {}),
                                    )
                                    # Combina con velocità di movimento
                                    velocity = max(
                                        velocity, velocities.get(hand, 0) * 0.3
                                    )
                                    break

                    # Normalizza la velocità
                    velocity = min(1.0, max(0.3, velocity))

                    # Suona localmente (FluidSynth if available, else drum_machine)
                    if audio_engine:
                        audio_engine.play(zone_name, velocity)
                    else:
                        drum_machine.play_sound(zone_name, velocity)

                    # Invia a Reaper se abilitato
                    if reaper_connector and reaper_connector.enabled:
                        reaper_connector.send_trigger(zone_name, velocity)

                    active_zones.add(zone_name)

                # Aggiorna visualizzazione
                if USE_VIDEO_OVERLAY and video_overlay:
                    # Modalità video overlay
                    video_overlay.clear()
                    video_overlay.update_frame(frame)

                    # Aggiorna pad attivi
                    for zone_name in active_zones:
                        video_overlay.set_active_pad(zone_name, True, 1.0)

                    # Disegna pad (configurazione fissa per batterista seduto)
                    video_overlay.draw_all_pads(key_points, None)

                    # Disegna calibrazione se attiva
                    if pad_calibrator.is_calibrating():
                        pad_calibrator.draw_calibration()

                    video_overlay.draw_info(current_fps, len(active_zones),
                            pattern_info={
                                'name': midi_player.current_pattern.name if midi_player.is_playing and midi_player.current_pattern else (pattern_player.current_pattern.name if pattern_player.current_pattern else 'Nessuno'),
                                'bpm': midi_player.current_pattern.bpm if midi_player.is_playing and midi_player.current_pattern else (pattern_player.current_pattern.bpm if pattern_player.current_pattern else 0),
                                'progress': midi_player.get_progress() if midi_player.is_playing else pattern_player.get_progress(),
                                'playing': midi_player.is_playing or pattern_player.is_playing,
                                'source': 'MIDI' if midi_player.is_playing else 'PRESET'
                            })
                    pygame.display.flip()
                elif virtual_env:
                    # Modalità 3D tradizionale
                    virtual_env.update(
                        key_points=key_points,
                        active_zones=active_zones,
                        fps=current_fps,
                        show_info=not ui_menu.is_active(),
                    )
            else:
                # Nessuna posa rilevata
                if USE_VIDEO_OVERLAY and video_overlay and frame is not None:
                    video_overlay.clear()
                    video_overlay.update_frame(frame)
                    video_overlay.draw_all_pads(None, None)
                    video_overlay.draw_info(current_fps, 0,
                            pattern_info={
                                'name': midi_player.current_pattern.name if midi_player.is_playing and midi_player.current_pattern else (pattern_player.current_pattern.name if pattern_player.current_pattern else 'Nessuno'),
                                'bpm': midi_player.current_pattern.bpm if midi_player.is_playing and midi_player.current_pattern else (pattern_player.current_pattern.bpm if pattern_player.current_pattern else 0),
                                'progress': midi_player.get_progress() if midi_player.is_playing else pattern_player.get_progress(),
                                'playing': midi_player.is_playing or pattern_player.is_playing,
                                'source': 'MIDI' if midi_player.is_playing else 'PRESET'
                            })
                    pygame.display.flip()
                elif virtual_env:
                    virtual_env.update(
                        fps=current_fps, show_info=not ui_menu.is_active()
                    )

            # Disegna il menu se attivo
            if ui_menu.is_active():
                ui_menu.draw()

            # Calcola FPS (ogni secondo)
            frame_count += 1
            current_time = time.time()
            if current_time - last_fps_time >= 1.0:
                current_fps = frame_count / (current_time - last_fps_time)
                if not ui_menu.is_active():
                    print(
                        f"FPS: {current_fps:.1f} | Zone attive: {len(active_zones)}",
                        end="\r",
                    )
                frame_count = 0
                last_fps_time = current_time

    except KeyboardInterrupt:
        print("\n\nInterruzione da tastiera...")
    except Exception as e:
        print(f"\n\nERRORE: {e}")
        import traceback

        traceback.print_exc()
    finally:
        # Cleanup
        print("\nChiusura applicazione...")
        pattern_player.stop()
        midi_player.stop()
        motion_tracker.release()
        drum_machine.stop_all()
        if reaper_connector:
            reaper_connector.close()
        if beatbox_detector:
            beatbox_detector.stop_recording()
        if virtual_env:
            virtual_env.close()
        if video_overlay:
            pygame.quit()
        print("Applicazione chiusa. Arrivederci!")


if __name__ == "__main__":
    main()
