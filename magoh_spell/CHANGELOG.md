# 1.0 – 26 novembre 2026

Prima versione pubblica di MAGOH Spell.

- **Progetti MAGOH in QGIS.** Creazione e apertura di progetti con archivio GeoPackage locale; interfaccia in italiano e inglese.
- **Schede e collegamenti.** Maschere per Interventi, Ritrovamenti ed Evidenze, con un pulsante che apre la pagina corrispondente della MAGOH Wiki, e navigazione dei collegamenti tra schede. Negli elenchi ogni Ritrovamento mostra il III livello e ogni Evidenza il IV livello dopo l’identificativo.
- **Codici delle schede.** Al salvataggio ogni nuova scheda riceve un codice leggibile, con sequenze distinte per tipo (per esempio `LSF-1`, `LSFR-1`, `LSFE-1`); i record importati mantengono l’ID MAGOH. Il comando Confronta codici con una copia offline segnala i conflitti tra due archivi.
- **Ricerca e filtri.** Ricerca per attributo, ID o voce di vocabolario; filtri per cronologia e categoria.
- **Importazione dalle API MAGOH.** In sola lettura, per Provincia, Comune o area. Il III livello dei ritrovamenti viene ricavato all’interno del II livello della scheda, così le denominazioni presenti in più rami (per esempio «reperti mobili») ricevono il codice corretto.
- **Esportazioni.** Schede PDF, con metodo stabile o Atlas, e backup del GeoPackage.
- **Conversione nel Template GNA 1.6.0 del 26 settembre 2026.** MOPR, DSC e MOSI in un pacchetto da controllare e completare, con i vocabolari ufficiali in locale nella cartella `vocabolari_GNA`.
  - Il vocabolario dei funzionari (FUR) e quello degli enti sono quelli ufficiali completi: il plugin GNA riconosce il funzionario responsabile e ne compila l’indirizzo e-mail.
  - Nessun testo supera la lunghezza dichiarata dal Template: DES, OSS e gli altri campi oltre il limite vengono ridotti senza spezzare le parole, segnalati nel report e chiusi dai riferimenti URL, sempre conservati; una DES ridotta rimanda alla scheda Intervento MAGOH, dove il testo è integrale.
  - `OGM_new` riceve la modalità di individuazione; quando in MAGOH la modalità è una fonte («dati di archivio», «dati bibliografici»), registrata in FNTP, la modalità si ricava dal tipo di intervento.
  - `DTR_new` riceve il periodo GNA coerente con gli anni: se gli anni non rientrano nel periodo MAGOH si sceglie il periodo più breve che li comprende; se mancano, DTSI e DTSF prendono gli estremi del periodo.
  - Compilatore e responsabile delle schede (CMPN, CMC, CMR) vengono dalla scheda di progetto, nella forma «Cognome, Nome» richiesta dal Template.
  - Il report si legge nella finestra Risultato; `conversion_log.csv` collega ogni scheda GNA alla scheda di origine e il manifesto riporta le esclusioni spaziali nella sezione `filtro_MOPR`. Le schede create con MAGOH Spell riportano in OSS e DOZ il proprio codice.

## Aggiornamento del 29 novembre 2026 (versione 1.0)

Correzioni al convertitore GNA, senza cambiare la versione del plugin.

- **FUR.** Il funzionario resta quello attuale, preso dalla scheda di progetto (MOPR). Se nel MOPR non è stato scelto nessun funzionario, il campo FUR del MOPR resta vuoto e viene segnalato, invece di contenere «{}». Se il MOPR indica più funzionari, nelle DSC e nei MOSI, che nel Template accettano un solo valore, si scrive il primo e lo si segnala, invece della lista «35,12».
- **OGM_new.** Anche gli interventi «Recupero occasionale» e «Non specificato» con fonte d'archivio o bibliografica ricevono la modalità di individuazione: «fonti orali/notizia». Le regole sono in `conversion/mapping_magoh_gna_1_6.json` (`OGM_new_da_tipologia`).
- **DSCT.** Le DSC con tipologia «Non specificato» ricevono la voce AMA 6 «ricognizione bibliografica e d'archivio», invece di restare vuote. La regola è in `conversion/mapping_magoh_gna_1_6.json` (`DSCT_AMA_da_tipologia`).
- **Profondità delle DSC (MTAR/MTA0).** Il Template vuole la quota 0 di riferimento (MTA0) ogni volta che è indicata la profondità relativa (MTAR), ma MAGOH non la registra. La profondità relativa ora si scrive in MTAS («Profondità massima raggiunta, relativa: -1,5 m. Quota 0 di riferimento non indicata nella scheda MAGOH.») e MTAR resta vuoto. Per gli scavi dal 2024 in poi senza nessuna quota il LEGGIMI segnala che va completata.
- **Profondità dei MOSI (MTAR).** Il Template ammette al massimo due decimali. I valori con più decimali vengono arrotondati e il valore MAGOH esatto si scrive in MTAS.
- **presa_visione.** Nel MOPR è sempre impostata a «sì», come richiede il Template. Resta l'obbligo di scaricare con il plugin GNA i MOSI già presenti prima dell'invio.
- **Report e LEGGIMI.** Allineati alle regole del Template: DTSI e DTSF vengono richiesti solo se DTR_new è un periodo con anni, non quando è vuoto o «non determinabile». Un CMPD vuoto prende l'anno di redazione del MOPR (CMA) e non viene più segnalato come errore. Il LEGGIMI indica il plugin GNA 1.6.1 o successivo.
