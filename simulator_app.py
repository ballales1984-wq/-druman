"""
Simulatore App Batteria - Mostra tutti i calcoli di trigger, latenza e modulazione
in tempo reale o simulato
"""

import time
import random
import numpy as np
from src.trigger_system import TriggerSystem


class DrumSimulator:
    """Simulatore completo che mostra tutti i calcoli insieme"""

    def __init__(self):
        """Inizializza il simulatore"""
        self.trigger_system = TriggerSystem()
        self.running = False
        self.simulation_mode = "realtime"  # 'realtime' o 'simulated'
        self.frame_count = 0

    def print_header(self):
        """Stampa header del simulatore"""
        print("=" * 80)
        print("🥁 DRUM SIMULATOR - Menu Principale")
        print("=" * 80)

    def show_menu(self):
        """Mostra il menu di scelta"""
        print("\nScegli modalità:")
        print("1. Simulazione (10 frame, 1s delay)")
        print("2. Demo tempo reale (10s, 2 FPS)")
        print("3. Modalità interattiva (input manuale)")
        print("4. Generazione batteria da audio (non disponibile)")
        print("5. Esci")
        print()

    def run_simulation(self, num_frames=10, delay=1.0):
        """Esegue una simulazione di più frame con delay"""
        print(f"\n🎬 Simulazione: {num_frames} frame, {delay}s delay\n")
        for i in range(num_frames):
            acc = random.uniform(0.5, 2.5)
            vel = random.uniform(0.0, 1.0)
            amp = random.uniform(0.0, 1.0)
            result = self.trigger_system.process_unified_trigger(
                foot_acceleration=acc,
                hand_velocity=vel,
                microphone_amplitude=amp,
            )
            print(f"Frame {i+1}: latency={result['total_latency']:.1f}ms | "
                  f"foot={result['triggers'].get('foot', {}).get('triggered', False)} | "
                  f"hand={result['triggers'].get('hand', {}).get('triggered', False)} | "
                  f"mic={result['triggers'].get('microphone', {}).get('triggered', False)}")
            time.sleep(delay)

    def run_realtime_demo(self, duration=10.0, fps=2.0):
        """Demo in tempo reale per una durata data"""
        print(f"\n⏱️  Demo tempo reale: {duration}s a {fps} FPS\n")
        end_time = time.time() + duration
        frame = 0
        while time.time() < end_time:
            frame += 1
            acc = random.uniform(0.5, 2.5)
            vel = random.uniform(0.0, 1.0)
            amp = random.uniform(0.0, 1.0)
            result = self.trigger_system.process_unified_trigger(
                foot_acceleration=acc,
                hand_velocity=vel,
                microphone_amplitude=amp,
            )
            print(f"Frame {frame}: latency={result['total_latency']:.1f}ms | "
                  f"sounds={[s['sound_name'] for s in result['sounds']]}")
            time.sleep(1.0 / fps)

    def interactive_mode(self):
        """Modalità interattiva con input manuale"""
        print("\n⌨️  Modalità interattiva. Inserisci valori o 'q' per uscire.\n")
        while True:
            try:
                acc_input = input("Accelerazione piede (g) [q=esci]: ").strip()
                if acc_input.lower() == 'q':
                    break
                acc = float(acc_input) if acc_input else None

                vel_input = input("Velocità mano (0-1): ").strip()
                vel = float(vel_input) if vel_input else None

                amp_input = input("Ampiezza microfono (0-1): ").strip()
                amp = float(amp_input) if amp_input else None

                result = self.trigger_system.process_unified_trigger(
                    foot_acceleration=acc,
                    hand_velocity=vel,
                    microphone_amplitude=amp,
                )
                print(f"  -> Latency totale: {result['total_latency']:.1f}ms")
                for tname, tdata in result['triggers'].items():
                    print(f"     {tname}: triggered={tdata['triggered']}, "
                          f"intensity={tdata['intensity']:.2f}")
                for s in result['sounds']:
                    print(f"     Suono: {s['sound_name']} volume={s['volume']:.2f}")
                print()
            except ValueError:
                print("  Valore non valido, riprova.\n")
            except (EOFError, KeyboardInterrupt):
                break

    def run(self):
        """Loop principale del simulatore"""
        self.print_header()
        while True:
            self.show_menu()
            try:
                scelta = input("Scelta [1-5]: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n👋 Arrivederci!\n")
                break

            if scelta == "1":
                self.run_simulation(num_frames=10, delay=1.0)
            elif scelta == "2":
                self.run_realtime_demo(duration=10.0, fps=2.0)
            elif scelta == "3":
                self.interactive_mode()
            elif scelta == "4":
                print("\n⚠️  Generazione da audio non disponibile in questo modulo.\n")
            elif scelta == "5":
                print("\n👋 Arrivederci!\n")
                break
            else:
                print("\n⚠️  Scelta non valida\n")


def main():
    """Punto di ingresso del simulatore"""
    simulator = DrumSimulator()
    try:
        simulator.run()
    except Exception as e:
        print(f"\n\n❌ Errore: {e}\n")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
