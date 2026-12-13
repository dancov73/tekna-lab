"""Il motore dei muscoli di Tekna Lab installato: un eseguibile a parte, con OpenSim e senza finestre. Lo
lancia Tekna Lab (`tva_modello.dove.Motore`): `motore` e `completo` sono i due programmi di `tva_modello`,
`prova` controlla che OpenSim si carichi e calcoli, senza i file del modello.

Nel pacchetto non c'è Moco, la parte di OpenSim che cerca i movimenti ottimi: Tekna Lab non la usa, e senza
restano fuori anche Ipopt e MUMPS, che hanno licenze loro. CasADi c'è: le librerie di OpenSim la vogliono."""

import sys
import types

sys.modules["opensim.moco"] = types.ModuleType("opensim.moco")  # `import opensim` lo cerca: lo trova vuoto


def prova(_argomenti: list[str]) -> int:
    import opensim

    modello = opensim.Model()
    corpo = opensim.Body("asta", 1.0, opensim.Vec3(0, -0.5, 0), opensim.Inertia(0.1, 0.1, 0.1))
    modello.addBody(corpo)
    modello.addJoint(opensim.PinJoint("perno", modello.getGround(), corpo))
    stato = modello.initSystem()
    modello.realizePosition(stato)
    altezza = round(modello.calcMassCenterPosition(stato).get(1), 6)
    print(f"così l'altezza è {altezza}", flush=True)
    return 0 if altezza == -0.5 else 1


def main() -> int:
    for uscita in (
        sys.stdout,
        sys.stderr,
    ):  # Windows scriverebbe le accentate a modo suo, e Tekna Lab le legge
        uscita.reconfigure(encoding="utf-8", errors="replace")

    from tva_modello import completo, motore

    quali = {"motore": motore.main, "completo": completo.main, "prova": prova}
    if sys.argv[1:2] and sys.argv[1] in quali:
        return quali[sys.argv[1]](sys.argv[2:])
    print("Questo programma lo usa Tekna Lab per calcolare i muscoli: si apre Tekna Lab, non questo.")
    return 2


if __name__ == "__main__":
    sys.exit(main())
