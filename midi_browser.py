#!/usr/bin/env python
"""
Browser interattivo per la MIDI Drum Library
Permette di esplorare, riprodurre e gestire i pattern MIDI
"""
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.midi_drum_library import MidiDrumLibrary, MidiPatternPlayer
from src.drum_machine import DrumMachine


def print_patterns(lib, category=None):
    """Stampa lista pattern"""
    if category:
        patterns = lib.get_patterns_by_category(category)
        print(f"\n=== {category.upper()} ({len(patterns)} pattern) ===")
    else:
        patterns = list(lib.patterns.values())
        print(f"\n=== TUTTI I PATTERN ({len(patterns)}) ===")
    
    for i, p in enumerate(patterns):
        drums = ', '.join(p.get_unique_drums())
        print(f"  {i+1:2d}. {p.name:30s} | {p.bpm:6.0f} BPM | {p.length_measures:2d} misure | {len(p.hits):3d} colpi | [{drums}]")


def print_categories(lib):
    """Stampa categorie"""
    print("\n=== CATEGORIE ===")
    for cat in sorted(lib.get_categories()):
        count = len(lib.categories.get(cat, []))
        print(f"  {cat:15s} : {count} pattern")


def interactive_browser():
    """Browser interattivo"""
    lib = MidiDrumLibrary("midi_library")
    
    # Drum machine per audio
    dm = DrumMachine(sample_rate=44100, master_volume=0.5)
    
    # Player MIDI
    midi_player = MidiPatternPlayer(reaper_connector=None, drum_machine=dm)
    
    # Callback per mostrare colpi
    def on_hit(hit):
        bar = hit.measure
        beat = hit.beat_in_measure
        print(f"  ▸ Bar {bar}, Beat {beat:.2f} | {hit.drum:6s} vel={hit.velocity}")
    
    midi_player.on_hit_callback = on_hit
    
    current_category = None
    
    print("=" * 60)
    print("MIDI DRUM LIBRARY BROWSER")
    print("=" * 60)
    
    while True:
        print_categories(lib)
        print_patterns(lib, current_category)
        
        print("\nComandi:")
        print("  [numero]  - Seleziona pattern per numero")
        print("  c <cat>   - Filtra per categoria (c all = tutte)")
        print("  p         - Play/Pausa pattern corrente")
        print("  s         - Stop")
        print("  n         - Prossimo pattern")
        print("  b         - Pattern precedente")
        print("  k         - Toggle loop")
        print("  + / -     - BPM +5 / -5")
        print("  i         - Importa file MIDI")
        print("  d <dir>   - Importa directory intera")
        print("  e         - Export pattern corrente a MIDI")
        print("  q         - Esci")
        
        if midi_player.current_pattern:
            status = "▶ PLAYING" if midi_player.is_playing else "⏸ PAUSED"
            prog = midi_player.get_progress() * 100
            print(f"\nCorrente: {midi_player.current_pattern.name} | {status} | {prog:.0f}% | Loop: {'ON' if midi_player.loop else 'OFF'}")
        
        try:
            cmd = input("\n> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            break
        
        if not cmd:
            continue
        
        parts = cmd.split()
        c = parts[0]
        
        if c == 'q':
            break
        
        elif c == 'c':
            if len(parts) > 1:
                cat = parts[1]
                if cat == 'all':
                    current_category = None
                elif cat in lib.get_categories():
                    current_category = cat
                else:
                    print(f"Categoria sconosciuta: {cat}")
            else:
                current_category = None
        
        elif c.isdigit():
            # Seleziona per numero
            idx = int(c) - 1
            patterns = lib.get_patterns_by_category(current_category) if current_category else list(lib.patterns.values())
            if 0 <= idx < len(patterns):
                pattern = patterns[idx]
                midi_player.load_pattern(pattern)
                print(f"Caricato: {pattern.name}")
            else:
                print("Numero non valido")
        
        elif c == 'p':
            if midi_player.current_pattern:
                if midi_player.is_playing:
                    midi_player.stop()
                    print("Pausa")
                else:
                    midi_player.play(loop=True)
                    print("Play")
            else:
                print("Nessun pattern caricato")
        
        elif c == 's':
            midi_player.stop()
            print("Stop")
        
        elif c == 'n':
            patterns = lib.get_patterns_by_category(current_category) if current_category else list(lib.patterns.values())
            if patterns:
                current_idx = 0
                if midi_player.current_pattern:
                    for i, p in enumerate(patterns):
                        if p.name == midi_player.current_pattern.name:
                            current_idx = i
                            break
                next_idx = (current_idx + 1) % len(patterns)
                midi_player.load_pattern(patterns[next_idx])
                if midi_player.is_playing:
                    midi_player.play(loop=True)
                print(f"Prossimo: {patterns[next_idx].name}")
        
        elif c == 'b':
            patterns = lib.get_patterns_by_category(current_category) if current_category else list(lib.patterns.values())
            if patterns:
                current_idx = 0
                if midi_player.current_pattern:
                    for i, p in enumerate(patterns):
                        if p.name == midi_player.current_pattern.name:
                            current_idx = i
                            break
                prev_idx = (current_idx - 1) % len(patterns)
                midi_player.load_pattern(patterns[prev_idx])
                if midi_player.is_playing:
                    midi_player.play(loop=True)
                print(f"Precedente: {patterns[prev_idx].name}")
        
        elif c == 'k':
            midi_player.loop = not midi_player.loop
            print(f"Loop: {'ON' if midi_player.loop else 'OFF'}")
        
        elif c == '+':
            if midi_player.current_pattern:
                midi_player.current_pattern.bpm = min(300, midi_player.current_pattern.bpm + 5)
                print(f"BPM: {midi_player.current_pattern.bpm}")
        
        elif c == '-':
            if midi_player.current_pattern:
                midi_player.current_pattern.bpm = max(40, midi_player.current_pattern.bpm - 5)
                print(f"BPM: {midi_player.current_pattern.bpm}")
        
        elif c == 'i':
            # Import singolo file
            try:
                import tkinter as tk
                from tkinter import filedialog
                root = tk.Tk()
                root.withdraw()
                filepath = filedialog.askopenfilename(
                    title="Seleziona file MIDI",
                    filetypes=[("MIDI files", "*.mid *.midi")]
                )
                root.destroy()
                if filepath:
                    cat = current_category or 'imported'
                    pattern = lib.import_midi_file(filepath, cat)
                    if pattern:
                        midi_player.load_pattern(pattern)
            except Exception as e:
                print(f"Errore import: {e}")
        
        elif c == 'd':
            # Import directory
            if len(parts) > 1:
                dirpath = parts[1]
                cat = parts[2] if len(parts) > 2 else 'imported'
                count = lib.import_directory(dirpath, cat)
                print(f"Importati {count} file da {dirpath}")
            else:
                try:
                    import tkinter as tk
                    from tkinter import filedialog
                    root = tk.Tk()
                    root.withdraw()
                    dirpath = filedialog.askdirectory(title="Seleziona directory MIDI")
                    root.destroy()
                    if dirpath:
                        cat = current_category or 'imported'
                        count = lib.import_directory(dirpath, cat)
                        print(f"Importati {count} file da {dirpath}")
                except Exception as e:
                    print(f"Errore import directory: {e}")
        
        elif c == 'e':
            # Export
            if midi_player.current_pattern:
                try:
                    import tkinter as tk
                    from tkinter import filedialog
                    root = tk.Tk()
                    root.withdraw()
                    filepath = filedialog.asksaveasfilename(
                        title="Salva pattern MIDI",
                        defaultextension=".mid",
                        filetypes=[("MIDI files", "*.mid")]
                    )
                    root.destroy()
                    if filepath:
                        if lib.create_midi_file(midi_player.current_pattern.name, filepath):
                            print(f"Esportato: {filepath}")
                        else:
                            print("Errore esportazione")
                except Exception as e:
                    print(f"Errore export: {e}")
            else:
                print("Nessun pattern caricato")
        
        else:
            print("Comando non riconosciuto")
        
        # Aggiorna player (simula loop)
        if midi_player.is_playing:
            for _ in range(10):
                midi_player.update()
                time.sleep(0.01)
    
    midi_player.stop()
    print("\nArrivederci!")


if __name__ == "__main__":
    interactive_browser()