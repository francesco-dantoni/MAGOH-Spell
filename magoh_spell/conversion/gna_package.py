# -*- coding: utf-8 -*-
"""Costruisce il pacchetto GNA 1.6.0 conferibile a partire dai dati MAGOH.

Il risultato è una copia del Template ufficiale — progetto QGIS e GeoPackage,
con i vocabolari in locale — con dentro il MOPR, le schede DSC e le schede MOSI.
Il conferimento si fa con il Plugin GNA ufficiale, installato a parte, come per
un Template compilato a mano: MAGOH Spell non comunica con il server del Geoportale.

Tutto quello che sta qui gira **senza QGIS**, e questo è il punto: il pacchetto
si può generare e verificare in un collaudo automatico invece che soltanto a
mano dentro QGIS.
"""

from __future__ import annotations

import json
import re
import shutil
import uuid
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from ..security import safe_extract
from .entity_summary import GEN_MOSI_PUNTUALE

from .gna_template_writer import (ErroreTemplate, ScrittoreTemplate, Vocabolari,
                                  _nv, _vuoto)

# ---------------------------------------------------------------- MOPR

CPR_REGEX = re.compile(r"^[A-Z-]+_(19[0-9]{2}|20[0-9]{2})_[0-9]{5}-[A-Z]{2,4}_[0-9]{6,9}(_[0-9]{2})?$")


def nome_file_progetto(nome):
    """Nome di file sicuro (Windows/macOS/Linux) per il pacchetto GNA."""
    testo = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', '_', str(nome or '')).strip().strip('.')
    testo = re.sub(r'\s+', ' ', testo)
    testo = testo[:120].rstrip(' .') or 'Progetto_GNA'
    if testo.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *('COM%d' % n for n in range(1, 10)), *('LPT%d' % n for n in range(1, 10))}:
        testo = 'Progetto_' + testo
    return testo


def cpr_valido(cpr):
    return bool(CPR_REGEX.match(str(cpr or "").strip()))


def chiavi_fur(valore):
    """Chiavi FUR del MOPR, nell'ordine: da «{35}», «{35,12}», «35» o «35,12»."""
    if _vuoto(valore):
        return []
    testo = str(valore).strip().strip("{}")
    return [k.strip().strip('"') for k in testo.split(",") if k.strip().strip('"')]


QUOTA_TEMPLATE = re.compile(r"^-?[0-9]+([.,][0-9]{1,2})?$")


def _metri(valore):
    return str(valore).strip().replace(".", ",")


def quota_template(valore):
    """Quota nella forma ammessa dal Template (al massimo due decimali).

    Restituisce (valore, nota). Un valore già ammesso passa invariato; uno con
    più decimali è arrotondato e la nota conserva il dato MAGOH esatto; uno non
    numerico non viene scritto e la nota lo riporta.
    """
    if _vuoto(valore):
        return None, ""
    # il Template controlla trim(replace(MTAR, '–', '-')): un valore che passa così resta invariato
    if QUOTA_TEMPLATE.match(str(valore).strip().replace("–", "-")):
        return valore, ""
    testo = re.sub(r"\s+", "", str(valore)).replace("–", "-")
    if QUOTA_TEMPLATE.match(testo):
        return testo, ""
    try:
        numero = Decimal(testo.replace(",", "."))
    except InvalidOperation:
        return None, "Profondità relativa nella scheda MAGOH: %s." % testo
    if not numero.is_finite():
        return None, "Profondità relativa nella scheda MAGOH: %s." % testo
    arrotondato = numero.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return str(arrotondato), ("Profondità relativa nella scheda MAGOH: %s m "
                              "(in MTAR arrotondata a due decimali)." % _metri(testo))


def _unisci(*testi):
    return "\n".join(t for t in (str(x).strip() for x in testi if not _vuoto(x)) if t) or None


# ---------------------------------------------------------------- pacchetto

GNA_TEMPLATE_SOURCE = "https://gna.cultura.gov.it/download.html"


class PacchettoGNA:
    """Riempie una copia del Template GNA 1.6.0 con i dati convertiti."""

    NOME_CARTELLA = "PROGETTO_GNA_1_6_0"

    def __init__(self, dir_plugin):
        self.dir_plugin = Path(dir_plugin)
        self.template_zip = self.dir_plugin / "resources" / "Template_GNA_1.6.0.zip"
        conv = self.dir_plugin / "conversion"
        self.voc = Vocabolari(conv / "gna_vocab_snapshot_1_6.json",
                              conv / "gna_vocab_cache.json")
        self.mappe = json.loads(
            (conv / "mapping_template_1_6.json").read_text(encoding="utf-8-sig"))
        self.avvisi = []
        self.da_completare = {}

    # -- preparazione -----------------------------------------------------

    def _estrai_template(self, destinazione: Path):
        from ..gna_template_resources import verified_template_bytes
        from io import BytesIO
        if not self.template_zip.exists():
            raise ErroreTemplate(
                "Il Template GNA 1.6.0 non è incluso nel plugin: manca %s"
                % self.template_zip.name)
        if destinazione.exists():
            raise ErroreTemplate('La cartella del pacchetto esiste già: scegliere una nuova destinazione. Nessun file è stato sostituito.')
        destinazione.mkdir(parents=True)
        with zipfile.ZipFile(BytesIO(verified_template_bytes())) as z:
            safe_extract(z, destinazione)
        # il Template può stare in una sottocartella dello zip
        gpkg = next(iter(sorted(destinazione.rglob("Template_GNA.gpkg"))), None)
        qgz = next(iter(sorted(destinazione.rglob("Template_GNA_1.6.qgz"))), None)
        if gpkg is None or qgz is None:
            raise ErroreTemplate(
                "La copia del Template non contiene Template_GNA.gpkg e Template_GNA_1.6.qgz.")
        if gpkg.parent != destinazione:
            # porta il contenuto al primo livello: il .qgz cerca ./Template_GNA.gpkg
            for x in list(gpkg.parent.iterdir()):
                shutil.move(str(x), str(destinazione / x.name))
            gpkg = destinazione / gpkg.name
            qgz = destinazione / qgz.name
        # the project to open is the one next to the GeoPackage, not the
        # reference copy kept in STILI/.
        accanto = gpkg.parent / "Template_GNA_1.6.qgz"
        if accanto.is_file():
            qgz = accanto
        return gpkg, qgz

    def _rinomina_pacchetto(self, gpkg: Path, qgz: Path, nome: str):
        """GeoPackage e progetto prendono il nome del progetto MAGOH Spell.

        Il progetto ufficiale punta a ./Template_GNA.gpkg: i riferimenti nel .qgs
        vengono riscritti verso il nuovo nome. Stili e plugin GNA restano invariati.
        """
        nuovo_gpkg = gpkg.with_name(nome + '.gpkg')
        nuovo_qgz = qgz.with_name(nome + '.qgz')
        if nuovo_gpkg != gpkg:
            gpkg.rename(nuovo_gpkg)
        vecchio = gpkg.name
        nuovo = nuovo_gpkg.name
        temporaneo = qgz.with_name(qgz.name + '.tmp')
        with zipfile.ZipFile(qgz) as sorgente, zipfile.ZipFile(temporaneo, 'w', zipfile.ZIP_DEFLATED) as destinazione:
            for info in sorgente.infolist():
                dati = sorgente.read(info.filename)
                nome_membro = info.filename
                if nome_membro.lower().endswith('.qgs'):
                    document = ET.fromstring(dati)
                    for elem in document.iter():
                        if elem.text:
                            elem.text = elem.text.replace(vecchio, nuovo)
                        for key, value in list(elem.attrib.items()):
                            elem.set(key, value.replace(vecchio, nuovo))
                    dati = ET.tostring(document, encoding='utf-8', xml_declaration=True)
                    nome_membro = nome + '.qgs'
                destinazione.writestr(nome_membro, dati)
        qgz.unlink()
        temporaneo.rename(nuovo_qgz)
        return nuovo_gpkg, nuovo_qgz

    # -- traduzioni comuni ------------------------------------------------

    def _segnala(self, campo, motivo):
        self.da_completare.setdefault(campo, motivo)

    def _fur_scheda(self, mopr):
        """FUR di DSC e MOSI: sempre il funzionario attuale, cioè quello del MOPR.

        Nel Template il campo delle DSC e dei MOSI è a scelta singola e ammette
        soltanto i funzionari del MOPR: se il MOPR ne indica più di uno si scrive
        il primo e lo si segnala.
        """
        chiavi = chiavi_fur(mopr.get("fur_key") or mopr.get("fur"))
        if len(chiavi) > 1:
            self._segnala("FUR", "il MOPR indica più funzionari (%s): nelle DSC e nei MOSI è "
                                 "stato scritto il primo (%s); dove la scheda è di un altro "
                                 "funzionario va cambiato nel Template" % (", ".join(chiavi), chiavi[0]))
        return chiavi[0] if chiavi else None

    def _codici_luogo(self, comune, sigla, regione):
        """I codici ISTAT che il Template si aspetta al posto dei nomi."""
        cod_reg = self.voc.chiave("Regioni_tb", regione)
        prov = self.voc.etichette("Province_tb")
        cod_prov = None
        if not _vuoto(sigla):
            for k, v in prov.items():
                if _nv(v) == _nv(sigla):
                    cod_prov = k
                    break
        pro_com = None
        # one index for all records instead of scanning ~8,000
        # municipalities (with text normalisation) for every DSC and MOSI.
        if getattr(self, '_indice_comuni', None) is None:
            self._indice_comuni = {}
            for k, v in (self.voc.dati.get("Comuni_tb") or {}).get("voci", {}).items():
                self._indice_comuni.setdefault(_nv(v.get("nome")), []).append((k, v))
        for k, v in self._indice_comuni.get(_nv(comune), ()) if not _vuoto(comune) else ():
            if not cod_prov or str(v.get('cod_prov')) == str(cod_prov):
                pro_com = k
                cod_prov = cod_prov or str(v.get("cod_prov") or "")
                cod_reg = cod_reg or str(v.get("cod_reg") or "")
                break
        if pro_com is None and not _vuoto(comune):
            self._segnala("PVCC / LCC",
                          'il codice ISTAT del comune "%s" non è nella copia locale dei '
                          "vocabolari: va scelto nel Template (elenco Comuni_tb)" % comune)
        return cod_reg, cod_prov, pro_com

    def _anni_da_dtr(self, dtr):
        a = self.voc.anni_dtr(dtr) if dtr else [None, None]
        return (a or [None, None])[0], (a or [None, None])[1]

    # -- costruzione ------------------------------------------------------

    def costruisci(self, risultato, mopr, cartella_uscita):
        """Scrive il pacchetto. `mopr` è un dizionario con i dati del progetto."""
        nome = nome_file_progetto(mopr.get('nome_progetto')) if mopr.get('nome_progetto') else ''
        nome_cartella = f"{nome}_GNA" if nome else self.NOME_CARTELLA
        cartella = Path(cartella_uscita) / nome_cartella
        self.spatial_filter=mopr.get('spatial_filter') or {}
        self.draft=bool(mopr.get('draft'))
        # record di staging -> (campo, valore) della chiave scritta nel GeoPackage
        self._chiavi_gna = {}
        gpkg, qgz = self._estrai_template(cartella)
        if nome:
            gpkg, qgz = self._rinomina_pacchetto(gpkg, qgz, nome)

        scrittore = ScrittoreTemplate(gpkg, self.voc)
        conteggi = {}
        try:
            cpr = str(mopr.get("cpr") or "").strip()
            if not mopr.get('draft') and not cpr_valido(cpr):
                raise ErroreTemplate(
                    "Il codice progetto (CPR) non ha la forma richiesta dal Template 1.6.0: "
                    "ENTE_ANNO_00000-XX_000000. Valore ricevuto: %r" % cpr)
            mopr_id = str(mopr.get("mopr_id") or uuid.uuid4())

            conteggi["MOPR"] = self._scrivi_mopr(scrittore, mopr, cpr, mopr_id)
            dsch_per_intervento, n_dsc = self._scrivi_dsc(scrittore, risultato, mopr, cpr)
            conteggi["DSC_multipolygon"] = n_dsc
            conteggi.update(self._scrivi_mosi(scrittore, risultato, mopr, cpr, mopr_id,
                                              dsch_per_intervento))
            for t in list(conteggi):
                if conteggi[t]:
                    scrittore.aggiorna_estensione(t)
            self.avvisi.extend(scrittore.avvisi)
            errori = list(scrittore.errori)
        finally:
            scrittore.chiudi()

        manifesto = self._manifesto(cartella, gpkg, qgz, cpr, conteggi, errori)
        self._scrivi_log(risultato, cartella)
        from ..gna_template_resources import prepare_offline_project
        prepare_offline_project(qgz)
        zip_path = self._comprimi(cartella)
        return {"cartella": str(cartella), "zip": str(zip_path), "gpkg": str(gpkg),
                "qgz": str(qgz), "conteggi": conteggi, "avvisi": list(self.avvisi),
                "errori": errori, "da_completare": dict(self.da_completare),
                "manifesto": manifesto}

    # -- MOPR -------------------------------------------------------------

    def _chiave_multipla(self, scrittore, sigla, valore):
        """valore per una ValueRelation a scelta multipla, nella forma «{chiave}».

        Un'etichetta scritta così com'è verrebbe mostrata da QGIS tra parentesi.
        """
        if _vuoto(valore):
            return None
        testo = str(valore).strip()
        if testo.startswith("{") and testo.endswith("}"):
            return testo
        chiave = scrittore.voc.chiave(sigla, testo)
        if chiave is None:
            self._segnala(sigla, '"%s" non è nel vocabolario %s del Template 1.6: da scegliere nel Template'
                          % (testo, sigla))
            return None
        return "{%s}" % chiave

    def _scrivi_mopr(self, scrittore, mopr, cpr, mopr_id):
        geom = mopr.get("geometria")
        if not geom:
            raise ErroreTemplate("Il MOPR non ha una geometria: disegnare l'area di progetto.")
        cod_reg, cod_prov, pro_com = self._codici_luogo(
            mopr.get("comune"), mopr.get("sigla"), mopr.get("regione"))
        attrs = {
            "EMC": mopr.get("emc") or None,
            "CPR": cpr,
            "AMB": "archeologico",
            "AMA": mopr.get("ama") or "studio/ricerca",
            "CTG": mopr.get("ctg") or "INDAGINE TERRITORIALE",
            "OGT": mopr.get("ogt"),
            "OGN": mopr.get("ogn"),
            "DES": mopr.get("des"),
            "OGM": self._chiave_multipla(scrittore, "OGM", mopr.get("ogm")),
            "LCS": "Italia",
            "LCR": mopr.get('lcr') or cod_reg, "LCP": mopr.get('lcp') or cod_prov, "LCC": mopr.get('lcc') or pro_com,
            "GEL": mopr.get('gel') or "localizzazione fisica",
            "GET": "georeferenziazione areale",
            "GEP": "WGS84",
            "GPT": mopr.get("gpt"), "GPM": mopr.get("gpm"), "GPBB": mopr.get("gpbb"),
            "MISZ": "area", "MISU": "mq",
            "DCMY": 3,
            # scelta multipla: «{35}» o «{35,12}»; nessun funzionario → NULL, non «{}»
            "FUR": ('{%s}' % ','.join(chiavi_fur(mopr.get("fur")))) if chiavi_fur(mopr.get("fur")) else None,
            "CMA": mopr.get("cma") or datetime.now().strftime("%Y"),
            "CMC": mopr.get("cmc"), "CMR": mopr.get("cmr"),
            "ADP": str(mopr.get('adp') or '1'), "RCGJ": "GNA",
            "DCMN": str(uuid.uuid4()),
            "MOPR_ID": mopr_id,
            "RCGH": str(uuid.uuid4()),
            "ENTE": mopr.get("ente"),
            "CAN": mopr.get("note"),
            # regola del progetto (29/11/2026): la presa visione dell'obbligo di
            # scaricare i MOSI già presenti è sempre dichiarata, come vuole il Template.
            "presa_visione": True,
            "upload_ok": False,
        }
        attrs = scrittore._traduci("MOPR", attrs, scrittore.CHIAVI_MOPR)
        if _vuoto(attrs.get("FUR")):
            self._segnala("FUR", "il funzionario responsabile si sceglie nel Template "
                                 "dall'elenco ufficiale FUR del Ministero")
        return scrittore.inserisci("MOPR", [(attrs, geom)])

    # -- DSC --------------------------------------------------------------

    def _scrivi_dsc(self, scrittore, risultato, mopr, cpr):
        righe = []
        dsch_per_intervento = {}
        tab_dsct = self.mappe.get("DSCT_via_AMA") or {}
        profondita_in_nota = 0
        for r in risultato.dsc:
            dsch = str(uuid.uuid4())
            src = str(r.get("_source_idscheda") or r.get("_source_id") or "")
            if src:
                dsch_per_intervento[src] = dsch
            self._chiavi_gna[id(r)] = ("DSCH", dsch)
            cod_reg, cod_prov, pro_com = self._codici_luogo(
                r.get("pvcc"), r.get("pvcp"), r.get("pvcr"))
            dsct = r.get("dsct")
            # senza lemma DSCT il convertitore può indicare direttamente la voce AMA
            dsct_ama = tab_dsct.get(str(dsct)) if dsct else (r.get("_dsct_ama") or None)
            if dsct and not dsct_ama:
                self._segnala("DSCT", 'la tipologia "%s" non ha una corrispondenza nel '
                                      "vocabolario AMA, a cui il Template collega DSCT" % dsct)
            anno = r.get("dscy") or ""
            # Il Template vuole la quota 0 di riferimento (MTA0) ogni volta che c'è la
            # profondità relativa (MTAR). MAGOH non la registra: la profondità va in
            # nota (MTAS) e MTAR resta vuoto (regola del progetto, 29/11/2026).
            mtar, mtas = r.get("mtar"), r.get("mtas")
            if not _vuoto(mtar) and _vuoto(r.get("mta0")):
                mtas = _unisci(mtas, "Profondità massima raggiunta, relativa: %s m. Quota 0 di "
                                     "riferimento non indicata nella scheda MAGOH." % _metri(mtar))
                mtar = None
                profondita_in_nota += 1
            if _vuoto(mtar) and _vuoto(r.get("mtam")) and str(anno).isdigit() and int(anno) >= 2024:
                self._segnala("MTA0 / MTAR",
                              "per gli scavi dal 2024 il Template chiede la profondità raggiunta: "
                              "quota assoluta (MTAM) oppure profondità relativa (MTAR) con la quota 0 "
                              "di riferimento (MTA0); da completare nel Template")
            attrs = {
                "TSK": "DSC", "LIR": "I", "ESC": "GNA",
                "DSCV": r.get("dscv"),
                "DSCH": dsch,
                "DSCN": str(uuid.uuid4()),
                "DSCD": str(anno) if anno else None,
                "DSCY": anno or None,
                "DSCM": r.get("dscm"),
                "DSCT": dsct_ama,
                "NSC": r.get("nsc"),
                "OSS": r.get("oss"),
                "PVCS": "Italia",
                "PVCR": cod_reg, "PVCP": cod_prov, "PVCC": pro_com,
                "PVCL": r.get("pvcl"), "PVCI": r.get("pvci"),
                "GEL": "localizzazione fisica",
                "GET": "georeferenziazione areale",
                "GEP": "WGS84",
                "GPT": r.get("gpt"), "GPM": r.get("gpm"), "GPBB": r.get("gpbb"),
                "BIBM": r.get("bibm"),
                "MTAR": mtar,
                "MTAS": mtas,
                "ADSP": "1",
                "CMPD": r.get("cmpd") or mopr.get("cma") or datetime.now().strftime("%Y"),
                "CMPN": mopr.get("cmc"),
                "RSR": r.get("rsr") or mopr.get("cmr"),
                "FUR": self._fur_scheda(mopr),
                "CPR_MOPR": cpr,
                "DSCEX": r.get("dscex"),
            }
            # DSCT arriva già come chiave AMA: si esclude dalla traduzione
            valore_dsct = attrs.pop("DSCT", None)
            attrs = scrittore._traduci("DSC_multipolygon", attrs,
                                       {k: v for k, v in scrittore.CHIAVI_DSC.items()
                                        if k != "DSCT"})
            attrs["DSCT"] = valore_dsct
            righe.append((attrs, r.get("_geometry")))
        if profondita_in_nota:
            self.avvisi.append("DSC: in %d schede la profondità relativa è scritta in MTAS, perché "
                               "la scheda MAGOH non indica la quota 0 di riferimento (MTA0)"
                               % profondita_in_nota)
        if righe and _vuoto(mopr.get("cmc")):
            self._segnala("CMPN", "il compilatore delle DSC è quello della scheda di progetto (MOPR), "
                                  "che non lo indica")
        if righe and _vuoto(mopr.get("fur_key")):
            self._segnala("FUR", "il funzionario responsabile si sceglie nel Template "
                                 "dall'elenco ufficiale FUR del Ministero")
        return dsch_per_intervento, scrittore.inserisci("DSC_multipolygon", righe)

    # -- MOSI -------------------------------------------------------------

    def _scrivi_mosi(self, scrittore, risultato, mopr, cpr, mopr_id, dsch_per_intervento):
        gruppi = (("MOSI_multipolygon", risultato.mosi_multipolygon, "georeferenziazione areale"),
                  ("MOSI_multilinea", risultato.mosi_multilinea, "georeferenziazione lineare"),
                  ("MOSI_multipoint", risultato.mosi_multipoint, "georeferenziazione puntuale"))
        conteggi = {}
        for tabella, righe_src, get in gruppi:
            if not righe_src:
                continue
            righe = []
            for r in righe_src:
                idv = str(r.get("id") or "").strip()
                self._chiavi_gna[id(r)] = (("ACCC", "%s_%s" % (cpr, idv)) if idv
                                           else ("id_viarch", ""))
                cod_reg, cod_prov, pro_com = self._codici_luogo(
                    r.get("lcc"), r.get("lcp"), r.get("lcr"))
                mtar, nota_quota = quota_template(r.get("mtar"))
                mtas = _unisci(r.get("mtas"), nota_quota)
                dtr = r.get("dtr")
                dtsi, dtsf = r.get("dtsi"), r.get("dtsf")
                if _vuoto(dtsi) or _vuoto(dtsf):
                    a, b = self._anni_da_dtr(dtr)
                    if _vuoto(dtsi) and a is not None:
                        dtsi = a
                    if _vuoto(dtsf) and b is not None:
                        dtsf = b
                    # come il Template: le date servono solo se DTR_new è un periodo con anni
                    richieste = not (_vuoto(r.get("dtr_new")) or r.get("_dtr_senza_anni"))
                    if richieste and (_vuoto(dtsi) or _vuoto(dtsf)):
                        self._segnala("DTSI / DTSF",
                                      "cronologia specifica assente e non deducibile dal periodo: "
                                      "va completata nel Template")
                attrs = {
                    "id_viarch": idv,
                    "ACCC": "%s_%s" % (cpr, idv) if idv else None,
                    "AMB": "archeologico",
                    "AMA": mopr.get("ama") or "studio/ricerca",
                    "OGD": r.get("ogd"),
                    "OGN": r.get("ogn"),
                    "OGB": r.get("ogb") or "dato non disponibile",
                    "OGZ": r.get("ogz"),
                    "OGT": r.get("ogt_key"),
                    "LCS": "Italia",
                    "LCR": cod_reg, "LCP": cod_prov, "LCC": pro_com,
                    "PVL": r.get("pvl"),
                    "DTR": dtr,
                    "DTT": None,  # MOD-03: mai compilato
                    "DTSI": dtsi, "DTSF": dtsf,
                    "DES": r.get("des"),
                    "DOZ": r.get("doz"),
                    "OGM": r.get("ogm"),
                    "OGM_new": r.get("ogm_new"),
                    "DTR_new": r.get("dtr_new"),
                    "FNTP": self.mappe.get("FNTP", {}).get(str(r.get("fntp")), r.get("fntp")),
                    "GEL": "localizzazione fisica",
                    "GET": get,
                    "GEP": "WGS84",
                    "GPT": r.get("gpt"), "GPM": r.get("gpm"), "GPBB": r.get("gpbb"),
                    # MOD-01: la nota dipende dal layer effettivo di esportazione.
                    "GEN": GEN_MOSI_PUNTUALE if tabella == "MOSI_multipoint" else None,
                    "CDGG": r.get("cdgg") or "dato non disponibile",
                    "BPT": "dato non disponibile",
                    "NVCT": r.get("nvct"),
                    "BIBM": r.get("bibm"),
                    "MTAM": r.get("mtam"), "MTAR": mtar, "MTAS": mtas,
                    "FUR": self._fur_scheda(mopr),
                    "CMA": r.get("cma") or mopr.get("cma"),
                    "CMC": mopr.get("cmc"),
                    "CMR": mopr.get("cmr"),
                    "ADP": "1", "DCMP": "4",
                    "DCMN": str(uuid.uuid4()),
                    "RCGJ": "GNA", "DSCJ": "GNA",
                    "SSK": "Non validata",
                    "CPR_MOPR": cpr, "VRRP": cpr, "MOPR_id": mopr_id,
                    "DSCH": dsch_per_intervento.get(str(r.get("_source_intervento_id") or "")),
                }
                if not _vuoto(r.get("ogt")) and not r.get('ogt_key'):
                    self._segnala("OGT",
                                  "la definizione di dettaglio MAGOH (III livello) non ha un "
                                  "corrispondente certo nel vocabolario OGT del GNA: è stata "
                                  "conservata nella sintesi OGN/DES; OGT va scelto nel Template")
                attrs = scrittore._traduci(tabella, attrs, scrittore.CHIAVI_MOSI)
                if str(attrs.get("AMA") or "") == "7" and (_vuoto(attrs.get("VRRO")) or _vuoto(attrs.get("VRRS"))):
                    self._segnala("VRRO / VRRS",
                                  "con l'ambito «archeologia preventiva: indagini preliminari» il "
                                  "Template chiede raggio e grado di rischio: vanno compilati nel Template")
                righe.append((attrs, r.get("_geometry")))
            conteggi[tabella] = scrittore.inserisci(tabella, righe)
        return conteggi

    # -- contorno ---------------------------------------------------------

    def _manifesto(self, cartella, gpkg, qgz, cpr, conteggi, errori):
        m = {
            "template_gna": "1.6.0",
            "fonte_template_gna": GNA_TEMPLATE_SOURCE,
            "generato": datetime.now().isoformat(timespec="seconds"),
            "origine": "MAGOH Spell",
            "CPR": cpr,
            "record_inseriti": conteggi,
            "stato": 'template_di_lavoro_da_completare' if getattr(self,'draft',False) else 'da_verificare',
            "filtro_MOPR": getattr(self,'spatial_filter',{}),
            "avvisi": self.avvisi[:200],
            "errori": errori[:200],
            "da_completare_nel_template": self.da_completare,
            "gpkg": gpkg.name, "qgz": qgz.name,
            "conferimento": ("Aprire " + qgz.name + ", scaricare con il Plugin GNA i MOSI "
                             "già presenti entro il MOPR, controllare e usare 'invia'."),
        }
        (cartella / "MAGOH_GNA_manifest.json").write_text(
            json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        righe = [
            "PACCHETTO GNA 1.6.0 GENERATO DA MAGOH",
            "=" * 46, "",
            "Contiene una copia adattata del Template GNA 1.6.0 con i dati MAGOH convertiti.",
            "Fonte del Template GNA: Geoportale Nazionale per l’Archeologia, Ministero della Cultura.",
            GNA_TEMPLATE_SOURCE,
            "",
            "Record inseriti:",
        ]
        for k, v in conteggi.items():
            righe.append("   %-22s %6d" % (k, v))
        if self.da_completare:
            righe += ["", "Da completare nel Template prima del conferimento:"]
            for campo, motivo in self.da_completare.items():
                righe.append("   %-14s %s" % (campo, motivo))
        righe += [
            "", "Come conferire:",
            "  1. Aprire " + qgz.name + " in QGIS.",
            "  2. Attivare il Plugin GNA aggiornato (1.6.1 o successivo, disponibile separatamente dal Geoportale GNA).",
            "  3. Scaricare i MOSI già presenti nel perimetro del MOPR.",
            "  4. Risolvere eventuali duplicati e completare i campi elencati sopra.",
            "  5. Usare la funzione 'invia' del Plugin GNA.",
            "",
            "MAGOH non invia nulla al server del Geoportale: il conferimento resta",
            "interamente nelle mani del software ministeriale.",
        ]
        (cartella / "LEGGIMI_MAGOH_GNA.txt").write_text("\n".join(righe), encoding="utf-8")
        return str(cartella / "MAGOH_GNA_manifest.json")

    def _scrivi_log(self, risultato, cartella):
        """Log di conversione dentro il pacchetto: lega ogni record GNA alla
        scheda MAGOH di partenza ed elenca anche i record esclusi, con il motivo.
        È l'unico posto in cui restano gli identificativi MAGOH."""
        from .serializers import LOG_COLS_PACCHETTO, log_rows, write_csv
        righe = log_rows(risultato, chiavi=getattr(self, "_chiavi_gna", {}))
        return write_csv(cartella / "conversion_log.csv", righe, LOG_COLS_PACCHETTO)

    def _comprimi(self, cartella: Path):
        zip_path = cartella.parent / (cartella.name + '.zip')
        if zip_path.exists():
            raise ErroreTemplate('Lo ZIP esiste già: nessun file è stato sostituito / ZIP already exists: nothing overwritten')
        with zipfile.ZipFile(zip_path, "x", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in sorted(cartella.rglob("*")):
                if p.is_file():
                    z.write(p, str(Path(cartella.name) / p.relative_to(cartella)))
        return zip_path
