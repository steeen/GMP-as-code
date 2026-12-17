# Official texts (verbatim)

Text of the official publications, taken in a browser from the publisher's own site (PDF text layer via pdf.js; for the eCFR, the page text of each section) and transferred in pieces. Each file's SHA-256 was computed in the browser and again here; they match. Page breaks are marked `<<<PAGE n>>>` and eCFR section breaks `<<<SECTION>>>`. Line breaks follow the source layout. `checks/check_official_texts.py` verifies the checksums in this table.

| File | Source | Retrieved | SHA-256 of the text |
|---|---|---|---|
| annex15_2015.txt | EudraLex Vol. 4, Annex 15 (2015), https://health.ec.europa.eu/system/files/2016-11/2015-10_annex15_0.pdf | 2026-12-17 | b01ebd15d15ee0c5f2575739646b803a7eb17cbdc926e7042b28d2b8ef78ac78 |
| ema_hbel_2014.txt | EMA/CHMP/CVMP/SWP/169430/2012, guideline on setting health-based exposure limits (2014), https://www.ema.europa.eu/en/documents/scientific-guideline/guideline-setting-health-based-exposure-limits-use-risk-identification-manufacture-different-medicinal-products-shared-facilities_en.pdf | 2026-12-17 | 8b8eff1f48907e7f47c88763402cb7de2ff0e8ef4c58998053a4c8fabe4a11fb |
| ema_hbel_qa_2018.txt | EMA/CHMP/CVMP/SWP/246844/2018, Q&A on the HBEL guideline (2018), https://www.ema.europa.eu/en/documents/other/questions-and-answers-implementation-risk-based-prevention-cross-contamination-production-and-guideline-setting-health-based-exposure-limits-use-risk-identification-manufacture-different_en.pdf | 2026-12-17 | 919524d0d0d92975bd29891eb78f2638340389929a5f07dc2fc5054268069385 |
| fda_process_validation_2011.txt | FDA, Process Validation: General Principles and Practices, Rev. 1 (January 2011), https://www.fda.gov/media/71021/download | 2026-12-17 | 8a5234be39dd9ac6b83b9ee14a7bb7b84677d1c0ad00718a7743f95f99524988 |
| cfr21_211_selected.txt | eCFR 21 CFR 211.22, 211.63, 211.65, 211.67, 211.68, 211.100 (eCFR "up to date as of 12/15/2026"; the eCFR is not the official legal edition), https://www.ecfr.gov/current/title-21/chapter-I/subchapter-C/part-211 | 2026-12-17 | 637c285b28a133c3319e0f18f2393116a758ab32893823ae1ea5c2e40f1944f9 |

EU documents are reused under the European Commission's reuse policy (Decision 2011/833/EU); EMA documents state that reproduction is authorised provided the source is acknowledged; FDA guidance documents are US government works. These files are the reference for checking `source/*_extract.md` word for word; the extracts stay the place where paragraphs are cited.
