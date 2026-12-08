"""Crea medistock/data/aifa.csv.gz (AIC;nome;descrizione;ditta) dal CSV «confezioni_fornitura» di AIFA (open data CC-BY 4.0)."""
import sys
from medistock import aifa

if __name__ == "__main__":
    n = aifa.compact_csv(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else str(aifa.BUNDLED))
    print(n, "confezioni")
