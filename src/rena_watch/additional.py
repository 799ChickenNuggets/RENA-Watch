"""Independent municipal records, RBQ licences, and cross-jurisdiction controls."""

import csv

import orjson
import pyarrow as pa
import pyarrow.parquet as pq
from bs4 import BeautifulSoup

from .common import LEADS, NORMAL, RAW, checkpoint, connect, count, export, init, save_json
from .lifecycle import attach, stage


def write(rows, dest):
    pq.write_table(pa.Table.from_pylist(rows), dest, compression="zstd")


def municipal():
    out = NORMAL / "mtl"
    out.mkdir(exist_ok=True)
    stats = {}
    for f in sorted((RAW / "mtl").glob("*.json")):
        kind = f.stem.rsplit("_", 1)[0]
        j = orjson.loads(f.read_bytes())["result"]
        rows = j["records"]
        stats[f.name] = dict(n=len(rows), columns=list(rows[0]), total=j["total"])
        if kind.startswith("m1_"):
            keep = [
                "_id",
                "IdentifiantContrat",
                "NumeroContrat",
                "NoResolution",
                "Entreprise",
                "Arrondissement",
                "AnneeContrat",
                "DateChargement",
                "TransactionID",
                "DateDechargement",
                "TypeTransaction",
                "volume",
            ]
        elif kind == "m22_0":
            keep = ["_id", "Numero_Fournisseur", "Nom_Fournisseur", "Autre_Nom", "Num_Entreprise_Quebec"]
        elif kind == "m22_1":
            continue
        elif kind == "m0_1":
            keep = [
                "_id",
                "NOM DU FOURNISSEUR",
                "NUMERO",
                "DATE D'APPROBATION",
                "DESCRIPTION",
                "SERVICE",
                "MONTANT",
            ]
        else:
            keep = [
                "_id",
                "FOURNISSEUR",
                "NO DE DOSSIER",
                "OBJET",
                "NO DECISION",
                "DATE SIGNATURE",
                "MONTANT",
                "SERVICE",
            ]
        fields = {
            k: [None if row.get(k) is None else str(row.get(k)) for row in rows]
            for k in keep
            if k in rows[0]
        }
        fields["src"] = [f.name] * len(rows)
        table = pa.table({k: pa.array(v, type=pa.string()) for k, v in fields.items()})
        pq.write_table(table, out / (f.stem + ".parquet"), compression="zstd")
    save_json(out / "sources.json", stats)
    f = RAW / "extra/m34_1.csv"
    with f.open(encoding="utf-8-sig", newline="") as g:
        rawcsv = csv.reader(g, delimiter=";")
        labels = next(csv.reader([next(rawcsv)[0]]))
        seq = []
        for i, row in enumerate(rawcsv, 2):
            z = next(csv.reader([";".join(row).rstrip(";")]))
            if len(z) != len(labels):
                raise ValueError((i, len(z)))
            seq.append(dict(zip(labels, z)) | {"original_row": i})
    write(seq, NORMAL / "longueuil.parquet")
    f = RAW / "extra/m25_0.json"
    licenses = orjson.loads(f.read_bytes())["Liste Licence"]
    keys = [
        "NEQ",
        "Nom de l'intervenant",
        "Numéro de licence",
        "Statut de la licence",
        "Restriction",
        "Date de délivrance",
        "Date de début de la restriction",
        "Date de fin de la restriction",
        "Code de région administrative",
    ]
    write([{k: r["Licence"].get(k) for k in keys} for r in licenses], NORMAL / "rbq.parquet")
    tab = BeautifulSoup((RAW / "fed/ineligible.html").read_bytes(), "lxml").select("table tr")
    banned = []
    for row in tab[1:]:
        cells = [c.get_text(" ", strip=True) for c in row.select("td,th")]
        if len(cells) == 5:
            banned.append(dict(name=cells[0], status=cells[2], starts=cells[3], ends=cells[4]))
    write(banned, NORMAL / "federal_list.parquet")
    return stats


def main():
    init()
    municipal()
    d = connect()
    attach(d)
    m = str(NORMAL).replace("'", "''")
    r = str(RAW).replace("'", "''")
    stage(
        d,
        "municipal",
        f"""
    CREATE OR REPLACE TABLE mtl_suppliers AS SELECT Numero_Fournisseur supplier_no,Nom_Fournisseur supplier_name,Autre_Nom other_name,
        neq_id(Num_Entreprise_Quebec) neq,src,_id FROM read_parquet('{m}/mtl/m22_0_*.parquet');
    CREATE OR REPLACE TABLE mtl_orders AS
     SELECT src,_id, 'approval' date_type, "NOM DU FOURNISSEUR" AS supplier, NUMERO AS reference,try_cast("DATE D'APPROBATION" as date) AS day_,
       DESCRIPTION AS title,SERVICE AS dept,try_cast(MONTANT AS decimal(22,4)) amount,NULL AS decision
     FROM read_parquet('{m}/mtl/m0_1_*.parquet')
     UNION ALL SELECT src,_id,'signature',FOURNISSEUR,"NO DE DOSSIER",
      coalesce(try_cast("DATE SIGNATURE" AS date),try_strptime("DATE SIGNATURE",'%m/%d/%Y')::date,
        CASE WHEN "DATE SIGNATURE"='04-févr-25' THEN date '2025-02-04' END),
      OBJET,SERVICE,try_cast(replace(replace(replace(MONTANT,' ',''),chr(160),''),chr(8239),'') AS decimal(22,4)),"NO DECISION"
     FROM read_parquet(['{m}/mtl/m2_1_*.parquet','{m}/mtl/m5_1_*.parquet','{m}/mtl/m7_*.parquet']);
    CREATE OR REPLACE TABLE snow AS SELECT * FROM read_parquet('{m}/mtl/m1_*.parquet',union_by_name=true);
    CREATE OR REPLACE TABLE snow_links AS
     WITH a AS (SELECT * FROM snow WHERE Entreprise IS NOT NULL),
      b AS (SELECT * FROM snow WHERE TransactionID IS NOT NULL)
     SELECT a.Entreprise,a.NumeroContrat,a.IdentifiantContrat,a.NoResolution,a.src,a.Arrondissement,b.src tx_src,
       b.TransactionID,try_cast(left(b.DateChargement,10) AS date) loaded,try_cast(left(b.DateDechargement,10) AS date) unloaded,
       b.TypeTransaction,b.volume FROM b LEFT JOIN a
       ON a.NumeroContrat=b.NumeroContrat AND a.IdentifiantContrat=b.IdentifiantContrat
       AND CASE split_part(a.src,'_',2) WHEN '1' THEN '2' WHEN '3' THEN '4' WHEN '6' THEN '5' WHEN '8' THEN '7'
         WHEN '10' THEN '9' WHEN '12' THEN '11' END = split_part(b.src,'_',2);
    CREATE OR REPLACE TABLE longueuil AS SELECT *,try_strptime(left(date_debut,8),'%Y%m%d')::date day_ FROM read_parquet('{m}/longueuil.parquet');
    CREATE OR REPLACE TABLE laval AS SELECT *,try_cast("date" AS date) day_ FROM read_csv('{r}/extra/m6_0.csv',delim=',',header=true,all_varchar=true);
    CREATE OR REPLACE TABLE rbq AS SELECT * FROM read_parquet('{m}/rbq.parquet');
    CREATE OR REPLACE TABLE licence_screen AS
       SELECT a.* FROM rbq a JOIN registered_anchors e ON e.neq=a.neq;
    """,
    )
    stage(
        d,
        "city screens",
        """
    CREATE OR REPLACE TABLE city_pool AS
      SELECT src,_id, 'Montréal '||date_type origin,supplier,reference,day_,title,dept,amount::varchar amount_label,decision FROM mtl_orders
      UNION ALL SELECT 'm34_1.csv',original_row::varchar,'Longueuil agreement',nom_fournisseur,numero_appel,day_,description_entente,
        type_entente,montant_initial,numero_entente FROM longueuil
      UNION ALL SELECT 'm6_0.csv', NULL, 'Laval register',contractant,"no-reference",day_,nature,NULL,montant,NULL FROM laval;
    CREATE OR REPLACE TABLE city_leads AS
      WITH a AS (SELECT DISTINCT nm,entity FROM anchors_names WHERE length(nm)>=5)
      SELECT c.*,a.entity,p.legal_name,p.listed,p.screen_end,p.last_seen,n.valid_from,n.valid_until,
        EXISTS(SELECT 1 FROM mtl_suppliers v WHERE v.neq=p.neq AND block_key(c.supplier) IN (block_key(v.supplier_name),block_key(v.other_name))) supplier_directory
       FROM city_pool c JOIN a ON a.nm=block_key(c.supplier) JOIN eligible_screen p ON a.entity=p.entity AND c.day_ BETWEEN p.listed AND p.screen_end
       LEFT JOIN req_names n ON n.nm=a.nm AND n.neq=p.neq AND c.day_>=n.valid_from AND (n.valid_until IS NULL OR c.day_<=n.valid_until)
       WHERE c.day_ BETWEEN '2021-12-27' AND '2026-12-26';
    CREATE OR REPLACE TABLE snow_screen AS
      WITH a AS (SELECT DISTINCT nm,entity FROM anchors_names WHERE length(nm)>=5),
       k AS (SELECT DISTINCT Entreprise,block_key(Entreprise) nm,block_key(split_part(Entreprise,' / ',1)) short_nm FROM snow WHERE Entreprise IS NOT NULL),
       j AS (SELECT DISTINCT k.Entreprise,a.entity FROM k JOIN a ON a.nm=k.nm OR a.nm=k.short_nm)
      SELECT s.Entreprise,s.NumeroContrat,s.IdentifiantContrat,s.NoResolution,s.src,j.entity,p.listed,p.screen_end,
        count(*) n_rows,count(distinct TransactionID) n_trips,min(loaded) first_trip,max(loaded) last_trip,
        count(distinct TransactionID) filter(loaded between p.listed+61 and p.screen_end) beyond_60
      FROM snow_links s JOIN j ON j.Entreprise=s.Entreprise JOIN eligible_screen p ON j.entity=p.entity
      WHERE loaded BETWEEN '2021-12-27' AND '2026-12-26' GROUP BY ALL;
    """,
    )
    stage(
        d,
        "federal",
        f"""
    CREATE OR REPLACE TABLE fed_listing AS SELECT * FROM read_parquet('{m}/federal_list.parquet');
    CREATE OR REPLACE TABLE fed_contracts AS SELECT reference_number,procurement_id,vendor_name,
      try_cast(contract_date as date) day_,left(vendor_postal_code,3) fsa,description_fr,contract_value,original_value,amendment_value,
      contract_period_start,delivery_date,instrument_type,owner_org,reporting_period
      FROM read_csv('{r}/fed/contracts.csv',header=true,all_varchar=true,delim=',',quote='"',escape='"');
    CREATE OR REPLACE TABLE fed_corps AS SELECT filename AS file_tag,"Numéro de société" corp_number,"Dénomination sociale - version 1" corp_name,
      "Dénomination sociale - version 2" alt,Statut AS status,"Détail du statut" detail FROM read_csv('{r}/fed/co?.csv',header=true,delim=',',quote='"',escape='"',all_varchar=true,filename=true,union_by_name=true);
    UPDATE fed_corps SET file_tag=regexp_extract(file_tag,'[^/]+$');
    """,
    )
    stage(
        d,
        "federal blocks",
        """
    CREATE OR REPLACE TABLE federal_link AS
     WITH m AS (SELECT DISTINCT nm,entity FROM anchors_names WHERE length(nm)>=6)
     SELECT b.*,m.entity FROM fed_listing b JOIN m ON block_key(b.name)=m.nm OR block_key(split_part(b.name,'(',1))=m.nm;
    CREATE OR REPLACE TABLE federal_activity AS
     WITH m AS (SELECT DISTINCT nm,entity FROM anchors_names WHERE length(nm)>=6)
     SELECT c.*,m.entity,p.listed,p.screen_end,
         day_ BETWEEN p.listed AND p.screen_end AS qc_screen
       FROM fed_contracts c JOIN m ON block_key(c.vendor_name)=m.nm JOIN eligible_screen p USING(entity)
       WHERE day_ BETWEEN '2021-12-27' AND '2026-12-26';
    CREATE OR REPLACE TABLE federal_entities AS
     WITH x AS (SELECT corp_number,unnest([corp_name,alt]) name,status,detail,file_tag FROM fed_corps),
     m AS (SELECT DISTINCT nm,entity FROM anchors_names WHERE length(nm)>=6)
     SELECT x.*,m.entity FROM x JOIN m ON block_key(x.name)=m.nm;
    """,
    )
    for t in [
        "federal_link",
        "federal_activity",
        "federal_entities",
        "licence_screen",
        "city_leads",
        "snow_screen",
    ]:
        export(d, t, LEADS / (t + ".csv"))
    totals = {
        k: count(d, k)
        for k in [
            "mtl_orders",
            "mtl_suppliers",
            "snow",
            "snow_links",
            "longueuil",
            "laval",
            "rbq",
            "fed_listing",
            "fed_contracts",
            "fed_corps",
            "city_leads",
            "snow_screen",
            "federal_link",
            "federal_activity",
            "federal_entities",
            "licence_screen",
        ]
    }
    save_json(NORMAL / "additional_counts.json", totals)
    checkpoint("additional", totals)
    d.close()


if __name__ == "__main__":
    main()
