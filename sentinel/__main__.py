import runpy
import sys
from pkgutil import iter_modules

from sentinel import comandos


def main() -> None:
    disponibles = sorted(m.name.replace("_", "-") for m in iter_modules(comandos.__path__))
    if len(sys.argv) < 2 or sys.argv[1] not in disponibles:
        print("Uso: python -m sentinel <comando> [opciones]\n\nComandos:")
        print("\n".join(f"  {nombre}" for nombre in disponibles))
        sys.exit(1)
    nombre = sys.argv.pop(1)
    sys.argv[0] = f"python -m sentinel {nombre}"
    runpy.run_module(f"sentinel.comandos.{nombre.replace('-', '_')}", run_name="__main__")


if __name__ == "__main__":
    main()
