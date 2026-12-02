#!/usr/bin/env python
"""
Script per importare batch di file MIDI nella libreria DrumMan
Uso: python import_midi_batch.py [directory] [categoria]
"""
import sys
import os
from pathlib import Path

# Aggiungi path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.midi_drum_library import MidiDrumLibrary


def main():
    if len(sys.argv) < 2:
        print("Uso: python import_midi_batch.py <directory> [categoria]")
        print("Esempio: python import_midi_batch.py ./my_midi_files rock")
        print("Categorie: rock, funk, jazz, latin, metal, pop, blues, reggae, hiphop, electronic, custom, imported")
        return
    
    directory = sys.argv[1]
    category = sys.argv[2] if len(sys.argv) > 2 else 'imported'
    
    if not os.path.isdir(directory):
        print(f"[ERRORE] Directory non trovata: {directory}")
        return
    
    print(f"Importazione MIDI da: {directory}")
    print(f"Categoria: {category}")
    print("-" * 50)
    
    lib = MidiDrumLibrary("midi_library")
    count = lib.import_directory(directory, category)
    
    print("-" * 50)
    print(f"Importati {count} file MIDI")
    
    # Mostra summary
    patterns = lib.get_patterns_by_category(category)
    for p in patterns:
        print(f"  - {p.name}: {len(p.hits)} colpi, {p.length_measures} misure, {p.bpm:.0f} BPM, {p.get_unique_drums()}")


if __name__ == "__main__":
    main()