"""Convert only the necessary REQ fields, discard personal address lines."""

import shutil
import tempfile
import zipfile
from pathlib import Path

import duckdb

from .common import NORMAL, RAW, checkpoint, export, init

COLUMNS = {
    "Entreprise": "NEQ,IND_FAIL,DAT_IMMAT,COD_REGIM_JURI,COD_INTVAL_EMPLO_QUE,COD_STAT_IMMAT,COD_FORME_JURI,DAT_STAT_IMMAT,COD_REGIM_JURI_CONSTI,DAT_MAJ_INDEX_NOM,COD_ACT_ECON_CAE,COD_ACT_ECON_CAE2,DAT_CONSTI",
    "Nom": "NEQ,NOM_ASSUJ,NOM_ASSUJ_LANG_ETRNG,STAT_NOM,TYP_NOM_ASSUJ,DAT_INIT_NOM_ASSUJ,DAT_FIN_NOM_ASSUJ",
    "FusionScissions": "NEQ,NEQ_ASSUJ_REL,DENOMN_SOC,COD_RELA_ASSUJ,DAT_EFCTVT",
    "ContinuationsTransformations": "NEQ,COD_TYP_CHANG,COD_REGIM_JURI,DAT_EFCTVT",
    "Etablissements": "NEQ,NO_SUF_ETAB,IND_ETAB_PRINC,COD_ACT_ECON,COD_ACT_ECON2,NOM_ETAB",
    "DomaineValeur": "TYP_DOM_VAL,COD_DOM_VAL,VAL_DOM_FRAN",
}


def convert():
    init()
    d = duckdb.connect()
    d.execute("set memory_limit='2500MB'; set threads=3; set preserve_insertion_order=false")
    z = zipfile.ZipFile(RAW / "req/JeuDonnees.zip")
    records = {}
    with tempfile.TemporaryDirectory() as t:
        for name, cols in COLUMNS.items():
            f = Path(t) / (name + ".csv")
            target = NORMAL / ("req_" + name + ".parquet")
            if not target.exists():
                with z.open(f.name) as src, f.open("wb") as dst:
                    shutil.copyfileobj(src, dst, 2**20)
                # The official UTF-8 data include quoted line breaks. Never silently skip malformed rows.
                rel = d.read_csv(
                    str(f),
                    header=True,
                    all_varchar=True,
                    delimiter=",",
                    quotechar='"',
                    escapechar='"',
                    sample_size=25000,
                )
                rel.create_view("source_data", replace=True)
                export(d, f"select {cols} from source_data", target)
            n = d.sql("select count(*) from read_parquet(?)", params=[str(target)]).fetchall()[0][0]
            print(name, n, flush=True)
            records[name] = dict(rows=n, fields=cols, member_date=z.getinfo(f.name).date_time)
    checkpoint("req", records)


if __name__ == "__main__":
    convert()
