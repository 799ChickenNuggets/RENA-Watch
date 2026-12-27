"""Time-aware name blocking and contemporaneous ID checks. No transfer of status."""

from .common import GRAPH, IDENTITY, LEADS, LIFE, checkpoint, connect, count, export, init
from .lifecycle import attach, stage


def main():
    init()
    d = connect()
    attach(d)
    stage(
        d,
        "company index",
        """
    CREATE OR REPLACE TABLE req_entities AS
    SELECT neq,try_cast(dat_consti AS date) constituted,try_cast(dat_immat AS date) registered,
           cod_act_econ_cae activity,cod_act_econ_cae2 activity_2,cod_intval_emplo_que size_band,
           cod_forme_juri form, cod_stat_immat state_code,try_cast(dat_stat_immat AS date) status_on
       FROM v_req_entreprise;
    CREATE OR REPLACE TABLE req_names AS
    WITH n AS (
        SELECT neq,unnest([nom_assuj,nom_assuj_lang_etrng]) name,stat_nom current_code,typ_nom_assuj name_type,
        try_cast(dat_init_nom_assuj AS date) valid_from,try_cast(dat_fin_nom_assuj AS date) valid_until FROM v_req_nom
        WHERE stat_nom IN ('A','V'))
    SELECT *,block_key(name) nm FROM n WHERE name IS NOT NULL;
    CREATE OR REPLACE TABLE registered_anchors AS
       SELECT DISTINCT entity,neq FROM eligible_screen;
    CREATE OR REPLACE TABLE anchors_names AS
      SELECT DISTINCT r.entity,r.name,block_key(r.name) nm,origin,NULL::DATE valid_from,NULL::DATE valid_until,
        min(r.observed) first_seen,max(r.observed) last_seen
      FROM rena_names r JOIN registered_anchors e USING(entity)
      GROUP BY r.entity,r.name,origin
      UNION ALL
      SELECT DISTINCT e.entity,n.name,n.nm,'req_'||n.name_type,n.valid_from,n.valid_until,NULL,NULL
        FROM req_names n JOIN registered_anchors e USING(neq);
    CREATE OR REPLACE TABLE aliases AS
      SELECT nm, count(distinct entity) alternatives,min(entity) first_entity
      FROM anchors_names WHERE length(nm)>=4 GROUP BY 1;
    CREATE OR REPLACE TABLE company_edges AS
    SELECT neq_assuj_rel source_neq,neq target_neq,denomn_soc related_name,cod_rela_assuj relation,
       try_cast(dat_efctvt AS date) effective FROM v_req_fusionscissions;
    CREATE OR REPLACE TABLE connected AS
      SELECT DISTINCT f.*,e.entity,
        CASE WHEN f.source_neq=e.neq THEN f.target_neq ELSE f.source_neq END neighbour,
        CASE WHEN f.source_neq=e.neq THEN 'listed is related party' ELSE 'listed is reporting party' END direction
      FROM company_edges f JOIN registered_anchors e ON e.neq=f.source_neq
      UNION
      SELECT DISTINCT f.*,e.entity,f.source_neq,'listed is reporting party'
      FROM company_edges f JOIN registered_anchors e ON e.neq=f.target_neq;
    CREATE OR REPLACE TABLE conversions AS
      SELECT * FROM v_req_continuationstransformations WHERE neq IN (SELECT neq FROM registered_anchors);
    """,
    )
    stage(
        d,
        "recovering identifiers",
        """
    CREATE OR REPLACE TABLE fo_calibration AS
        SELECT fo, min(neq) only_neq,count(distinct neq) alternatives,count(*) occurrences,
             count(*) filter(neq=substr(fo,4)) agreements
        FROM (SELECT fo,neq FROM award_versions WHERE era='renewed' AND neq IS NOT NULL
              UNION ALL SELECT fo,neq FROM bidder_versions WHERE era='renewed' AND neq IS NOT NULL)
        WHERE regexp_full_match(fo,'FO-[0-9]{10}') GROUP BY 1;
    CREATE OR REPLACE TABLE bridge AS
       SELECT a.raw_id,min(x.neq) legacy_neq,count(distinct x.neq) alternatives
       FROM contracts a JOIN superseded x ON (x.ocid=a.ocid AND x.award_on=a.award_on AND x.amount=a.amount AND block_key(a.name)=block_key(x.name))
       WHERE a.neq IS NULL AND x.neq IS NOT NULL GROUP BY a.raw_id;
    CREATE OR REPLACE TABLE id_crosswalk AS
    WITH a AS (
      SELECT raw_id,ocid,award_on,era,fo,name,neq,block_key(name) nm,CASE WHEN era='renewed' AND regexp_full_match(fo,'FO-[0-9]{10}') THEN substr(fo,4) END fo_candidate FROM contracts),
    official AS (
      SELECT a.raw_id,count(distinct n.neq) alternatives,min(n.neq) alias_neq,
           bool_or(n.neq=a.neq) exact_named,bool_or(n.neq=a.fo_candidate) fo_named
      FROM a JOIN req_names n ON a.nm=n.nm AND a.award_on>=n.valid_from AND (n.valid_until IS NULL OR a.award_on<=n.valid_until)
      GROUP BY a.raw_id)
    SELECT a.*,o.alternatives name_alternatives,o.alias_neq,o.exact_named,o.fo_named,
      b.legacy_neq,b.alternatives bridge_alternatives,
      CASE WHEN a.neq IS NOT NULL THEN a.neq
           WHEN a.fo_candidate IS NOT NULL AND (o.fo_named OR (f.only_neq=a.fo_candidate AND f.alternatives=1)) AND
              (b.legacy_neq IS NULL OR b.legacy_neq=a.fo_candidate) THEN a.fo_candidate
           WHEN b.alternatives=1 AND (a.fo_candidate IS NULL OR a.fo_candidate=b.legacy_neq) THEN b.legacy_neq
           ELSE NULL END resolved,
      CASE WHEN a.neq IS NOT NULL THEN 'reported NEQ'
           WHEN resolved IS NOT NULL AND resolved=a.fo_candidate THEN 'supported renewed FO'
           WHEN resolved IS NOT NULL THEN 'legacy concordance'
           WHEN o.alternatives=1 AND length(a.nm)>=6 THEN 'single dated name lead'
           WHEN o.alternatives>1 THEN 'ambiguous dated name'
           ELSE 'unresolved' END method_id,
      CASE WHEN o.alternatives IS NOT NULL AND NOT coalesce(o.exact_named,false) AND a.neq IS NOT NULL
        THEN 'reported NEQ not among dated name candidates' ELSE 'no automatic adjudication' END flag
      FROM a LEFT JOIN official o USING(raw_id)
      LEFT JOIN fo_calibration f USING(fo) LEFT JOIN bridge b USING(raw_id);
    CREATE OR REPLACE TABLE resolved_contracts AS SELECT s.*,x.resolved,x.method_id,x.nm,x.name_alternatives,
      x.alias_neq,x.exact_named,x.flag,x.fo_candidate,coalesce(x.resolved,'name:'||nullif(x.nm,''),'record:'||s.raw_id) supplier_key
      FROM contracts s JOIN id_crosswalk x USING(raw_id);
    CREATE OR REPLACE TABLE ledger AS SELECT * FROM resolved_contracts WHERE in_window AND active_award;
    CREATE OR REPLACE TABLE alias_signals AS
      SELECT DISTINCT l.raw_id,l.seao,l.name,l.neq,l.resolved,l.award_on,l.amount,a.entity,a.origin,a.valid_from,a.valid_until,
        l.name_alternatives,l.alias_neq,p.period_id,p.listed,p.screen_end,
        coalesce(l.award_on>=a.valid_from AND (a.valid_until IS NULL OR l.award_on<=a.valid_until),false) dated,
        l.resolved IS DISTINCT FROM a.entity mismatch
       FROM ledger l JOIN anchors_names a ON l.nm=a.nm JOIN eligible_screen p ON a.entity=p.entity
       WHERE length(l.nm)>=4 AND l.award_on BETWEEN p.listed AND p.screen_end;
    CREATE OR REPLACE TABLE identity_parties AS
       SELECT x.*, EXISTS(SELECT 1 FROM req_entities r WHERE r.neq=x.resolved) registry_found,
            EXISTS(SELECT 1 FROM registered_anchors e WHERE e.neq=x.resolved) listed_some_time,
            CASE WHEN resolved IS NULL THEN 'unresolved'
                 WHEN x.method_id='reported NEQ' THEN 'exact reported field'
                 ELSE 'supported deterministic link' END evidence_class,
            'machine screen' review_status
       FROM id_crosswalk x JOIN scope s USING(raw_id);
    """,
    )
    stage(
        d,
        "corporate links",
        """
    CREATE OR REPLACE TABLE edge_activity AS
      SELECT c.entity,c.neighbour,c.relation,c.direction,c.effective,p.listed,p.screen_end,
        l.raw_id,l.seao,l.reference,l.buyer,l.name,l.award_on,l.amount,l.method_id,
        l.award_on BETWEEN greatest(c.effective,p.listed) AND p.screen_end AND c.effective IS NOT NULL after_both
      FROM connected c JOIN eligible_screen p USING(entity) JOIN ledger l ON l.resolved=c.neighbour;
    CREATE OR REPLACE TABLE same_name_links AS
    WITH anchored AS (SELECT a.*,p.listed,p.screen_end FROM anchors_names a JOIN eligible_screen p USING(entity)
      WHERE a.origin like 'req_%' AND length(nm)>=8)
    SELECT DISTINCT a.entity,a.name,a.nm,a.origin,a.valid_from,a.valid_until,n.neq neighbour,n.name_type,n.valid_from other_start,
      n.valid_until other_end,a.listed,a.screen_end,e.constituted, e.activity
      FROM anchored a JOIN req_names n ON n.nm=a.nm AND n.neq<>a.entity
      LEFT JOIN req_entities e ON n.neq=e.neq
      WHERE n.valid_from BETWEEN (a.listed-730) AND a.screen_end
      AND n.neq IN (SELECT resolved FROM ledger);
    CREATE OR REPLACE TABLE successor_screen AS
       SELECT DISTINCT n.entity,n.neighbour,n.nm,n.listed,n.screen_end,n.other_start,n.constituted,l.award_on,l.seao,
            l.buyer,l.raw_id,l.name,l.amount, EXISTS(SELECT 1 FROM connected z WHERE z.entity=n.entity AND z.neighbour=n.neighbour) registry_link
       FROM same_name_links n JOIN ledger l ON l.resolved=n.neighbour AND l.award_on BETWEEN greatest(n.other_start,n.listed) AND least(n.screen_end,n.other_end);
    """,
    )
    for t, p in [
        ("identity_parties", IDENTITY),
        ("anchors_names", IDENTITY),
        ("alias_signals", LEADS),
        ("connected", GRAPH),
        ("edge_activity", GRAPH),
        ("conversions", GRAPH),
        ("successor_screen", LEADS),
        ("same_name_links", GRAPH),
    ]:
        export(d, t, p / (t + (".parquet" if t == "identity_parties" else ".csv")))
    export(d, "ledger", LIFE / "ledger.parquet")
    checkpoint(
        "matching",
        {
            t: count(d, t)
            for t in [
                "req_names",
                "identity_parties",
                "anchors_names",
                "connected",
                "conversions",
                "edge_activity",
                "successor_screen",
                "alias_signals",
            ]
        }
        | dict(
            identity=d.execute(
                "select method_id,count(*),count(distinct resolved) from ledger group by 1 order by 1"
            ).fetchall()
        ),
    )
    d.close()


if __name__ == "__main__":
    main()
