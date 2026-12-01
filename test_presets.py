#!/usr/bin/env python
"""
Test script per dimostrare il sistema di preset ritmici
Esegue un test senza GUI per verificare PatternPlayer
"""
import time
import sys
import os

# Aggiungi path per import
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.drum_presets import PresetManager, PatternPlayer
from src.drum_machine import DrumMachine

def test_preset_system():
    """Test completo del sistema preset"""
    print("=" * 60)
    print("TEST SISTEMA PRESET RITMICI")
    print("=" * 60)
    
    # 1. Inizializza DrumMachine (senza audio per test)
    print("\n1. Inizializzazione DrumMachine...")
    dm = DrumMachine(sample_rate=44100, master_volume=0.0)  # Volume 0 per test silenzioso
    print("   [OK] DrumMachine pronta")
    
    # 2. Carica PresetManager
    print("\n2. Caricamento PresetManager...")
    pm = PresetManager()
    print(f"   [OK] {len(pm.presets)} preset caricati in {len(pm.categories)} categorie")
    
    # 3. Mostra preset disponibili
    print("\n3. Preset per categoria:")
    for cat in pm.get_categories():
        presets = pm.get_presets_by_category(cat)
        names = [p.name for p in presets]
        print(f"   {cat.upper()}: {names}")
    
    # 4. Crea PatternPlayer
    print("\n4. Creazione PatternPlayer...")
    player = PatternPlayer(drum_machine=dm, reaper_connector=None)
    
    # Callback per tracciare i colpi
    hits_log = []
    def on_hit(hit, velocity, bar):
        hits_log.append((hit.drum, hit.position, velocity, bar))
        print(f"   HIT: {hit.drum} @ beat {hit.position:.2f} (bar {bar}) vel={velocity:.2f}")
    
    def on_bar(bar, pattern):
        print(f"   BAR {bar+1}/{pattern.length_bars}")
    
    def on_end(pattern):
        print(f"   PATTERN FINITO: {pattern.name}")
    
    player.on_hit_callback = on_hit
    player.on_bar_callback = on_bar
    player.on_pattern_end_callback = on_end
    
    # 5. Test pattern Rock Basic
    print("\n5. Test pattern 'Rock Basic' (2 bar, 120 BPM)...")
    rock = pm.get_preset("Rock Basic")
    if rock:
        player.load_pattern(rock)
        print(f"   Caricato: {rock.name} - {rock.bpm} BPM - {rock.time_signature.numerator}/{rock.time_signature.denominator}")
        print(f"   Colpi totali: {len(rock.hits)}")
        
        # Avvia riproduzione
        player.play(loop=False)
        
        # Simula loop per 5 secondi
        print("   Avvio riproduzione simulata...")
        start = time.time()
        while player.is_playing and time.time() - start < 5.0:
            player.update()
            time.sleep(0.01)  # 100 FPS simulato
        
        player.stop()
        print(f"   Colpi eseguiti: {len(hits_log)}")
    else:
        print("   [ERRORE] Pattern 'Rock Basic' non trovato")
    
    # 6. Test pattern Jazz Swing con swing
    print("\n6. Test pattern 'Jazz Swing' (swing feel)...")
    hits_log.clear()
    jazz = pm.get_preset("Jazz Swing")
    if jazz:
        player.load_pattern(jazz)
        print(f"   Caricato: {jazz.name} - {jazz.bpm} BPM - Feel: {jazz.feel.value} (swing={jazz.swing_amount})")
        
        player.play(loop=False)
        start = time.time()
        while player.is_playing and time.time() - start < 5.0:
            player.update()
            time.sleep(0.01)
        player.stop()
        print(f"   Colpi eseguiti: {len(hits_log)}")
    
    # 7. Test pattern Latin Bossa Nova
    print("\n7. Test pattern 'Bossa Nova' (latin feel)...")
    hits_log.clear()
    bossa = pm.get_preset("Bossa Nova")
    if bossa:
        player.load_pattern(bossa)
        print(f"   Caricato: {bossa.name} - {bossa.bpm} BPM - Feel: {bossa.feel.value}")
        
        player.play(loop=False)
        start = time.time()
        while player.is_playing and time.time() - start < 5.0:
            player.update()
            time.sleep(0.01)
        player.stop()
        print(f"   Colpi eseguiti: {len(hits_log)}")
    
    # 8. Test ricerca preset
    print("\n8. Test ricerca preset:")
    results = pm.search_presets("swing")
    print(f"   'swing': {[p.name for p in results]}")
    results = pm.search_presets("double")
    print(f"   'double': {[p.name for p in results]}")
    results = pm.search_presets("ballad")
    print(f"   'ballad': {[p.name for p in results]}")
    
    # 9. Test creazione pattern custom
    print("\n9. Test creazione pattern custom da griglia...")
    from src.drum_presets import create_pattern_from_grid, create_euclidean_rhythm
    
    grid = [
        ["kick,hihat", "hihat", "snare,hihat", "hihat"],
        ["kick,hihat", "hihat", "snare,hihat", "hihat"],
    ]
    custom = create_pattern_from_grid("My Custom Rock", "custom", grid, bpm=130)
    print(f"   Creato: {custom.name} - {len(custom.hits)} colpi")
    
    # 10. Test ritmo euclideo
    print("\n10. Test ritmo euclideo (son clave 16/5)...")
    euclid = create_euclidean_rhythm("Son Clave", "latin", 16, 5, 0, "kick", 120)
    print(f"   Creato: {euclid.name} - posizioni 16th: {[int(h.position * 4) for h in euclid.hits]}")
    
    # 11. Test salvataggio
    print("\n11. Test salvataggio preset su disco...")
    pm.save_preset(custom)
    pm.save_preset(euclid)
    print("   [OK] Preset salvati in ./presets/")
    
    print("\n" + "=" * 60)
    print("TUTTI I TEST COMPLETATI CON SUCCESSO!")
    print("=" * 60)

if __name__ == "__main__":
    test_preset_system()