# Distress filings feed: Phase 0 recon (EDGAR endpoints)

_Dec 22 2026. Real requests made from GitHub Actions with the repo's SEC User-Agent (25 requests). Raw output below, unedited apart from this header._

## What each endpoint returns

| Endpoint | Has 8-K item codes | Has filing date | Has ticker | Has matched text | Notes |
|---|---|---|---|---|---|
| Daily form index `Archives/edgar/daily-index/YYYY/QTRn/form.YYYYMMDD.idx` | No | Yes | No | No | One fixed-width file per day (~1 MB, ~5,000 rows), every form type. Posted about 10 PM Eastern. |
| Submissions API `data.sec.gov/submissions/CIK##########.json` | Yes (`items`, comma string) | Yes | Yes (`tickers`, `exchanges`) | No | One request per company, so it cannot discover filings; good only for enrichment. |
| Full-text search `efts.sec.gov/LATEST/search-index` | Yes (`items`, list) | Yes (`file_date`) | Inside `display_names`, e.g. "Enviri Corp  (NVRI)  (CIK 0002104052)" | No. No highlight or snippet field comes back | Works with no `q` (lists every filing of a form type). Page size capped at 100 (`size=200` returned 100). Fails near 10,000 results. Hits are per document, so one filing can appear more than once. 3 of 20 requests returned HTTP 500 and need retries. |

## 90-day volumes seen (Sep 20 to Dec 18 2026, document hits, before de-duplication)

- 8-K text "Item 1.03": 81. "Item 2.04": 86. "Item 3.01": 411. "Item 2.06": 18. "Item 4.02": request failed (HTTP 500).
- NT 10-K + NT 10-Q: 347. T-3: 2 (plus one on Dec 21). SC TO-I: 383, and every sample checked was an investment fund's share repurchase, not a debt tender.
- 8-K mentioning forbearance, "restructuring support agreement" or waiver: 6,497 (the word "waiver" alone is far too common).
- 10-K/10-Q with "substantial doubt" and "going concern": 50 in one week.

## Raw probe output

```
===== 1. DAILY INDEX =====
[200] https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/index.json  (44,166 bytes)
entries: 330 | last 6: [('sitemap.20261214.xml', '12/14/2026 10:07:51 PM', '811 KB'), ('sitemap.20261215.xml', '12/15/2026 10:09:21 PM', '942 KB'), ('sitemap.20261216.xml', '12/16/2026 10:08:36 PM', '879 KB'), ('sitemap.20261217.xml', '12/17/2026 10:07:46 PM', '1069 KB'), ('sitemap.20261218.xml', '12/18/2026 10:07:59 PM', '981 KB'), ('sitemap.20261221.xml', '12/21/2026 10:08:02 PM', '1056 KB')]
[200] https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/form.20261217.idx  (978,999 bytes)
--- header + first rows of form.20261217.idx
Description:           Daily Index of EDGAR Dissemination Feed by Form Type
Last Data Received:    Dec 17, 2026
Comments:              webmaster@sec.gov
Anonymous FTP:         ftp://ftp.sec.gov/edgar/
 
 
 
 
Form Type   Company Name                                                  CIK
      Date Filed  File Name
---------------------------------------------------------------------------------------------------------------------------------------------
1-A POS          Connect Invest II LLC                                         1831623     20261217    edgar/data/1831623/0001171520-26-000359.txt                                                
1-A POS          Connect Invest III LLC                                        2051100     20261217    edgar/data/2051100/0001171520-26-000360.txt                                                
1-A/A            MINISTRY PARTNERS INVESTMENT COMPANY, LLC                     944130      20261217    edgar/data/944130/0000944130-26-000034.txt                                                
rows: 5025 | counts: {'8-K': 238, '8-K/A': 18, 'NT 10-K': 0, 'NT 10-Q': 0, 'T-3': 0, 'SC TO-I': 0, 'SC TO-I/A': 1, '10-K': 16, '10-Q': 4, 'NT 20-F': 0, '25': 1, '15-12G': 0, '15-12B': 0}
[200] https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/form.20261218.idx  (898,171 bytes)
--- header + first rows of form.20261218.idx
Description:           Daily Index of EDGAR Dissemination Feed by Form Type
Last Data Received:    Dec 18, 2026
Comments:              webmaster@sec.gov
Anonymous FTP:         ftp://ftp.sec.gov/edgar/
 
 
 
 
Form Type   Company Name                                                  CIK
      Date Filed  File Name
---------------------------------------------------------------------------------------------------------------------------------------------
1-A POS          Olympic Group Inc                                             2129106     20261218    edgar/data/2129106/0001213900-26-130867.txt                                                
1-A POS          Wahed Real Estate Fund I LLC                                  2092195     20261218    edgar/data/2092195/0002092195-26-000004.txt                                                
1-A POS          Wellstreet Realty, Inc.                                       2041878     20261218    edgar/data/2041878/0001493152-26-057388.txt                                                
rows: 4610 | counts: {'8-K': 239, '8-K/A': 10, 'NT 10-K': 0, 'NT 10-Q': 0, 'T-3': 0, 'SC TO-I': 9, 'SC TO-I/A': 4, '10-K': 4, '10-Q': 10, 'NT 20-F': 0, '25': 1, '15-12G': 2, '15-12B': 0}
   sample: SC TO-I          599 Fund LLC                                                  2066313     20261218    edgar/data/2066313/0001580642-26-008442.txt                                                
   sample: SC TO-I          Carlyle Credit Solutions                                      2144472     20261218    edgar/data/2144472/0002144472-26-000033.txt                                                
[200] https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/form.20261221.idx  (966,902 bytes)
--- header + first rows of form.20261221.idx
Description:           Daily Index of EDGAR Dissemination Feed by Form Type
Last Data Received:    Dec 21, 2026
Comments:              webmaster@sec.gov
Anonymous FTP:         ftp://ftp.sec.gov/edgar/
 
 
 
 
Form Type   Company Name                                                  CIK
      Date Filed  File Name
---------------------------------------------------------------------------------------------------------------------------------------------
1                TLD Markets, Inc. (Security Futures Product Exchange)         2171360     20261218    edgar/data/2171360/9999999997-26-001950.txt                                                
1-A POS          Masterworks Vault 6, LLC                                      2074702     20261221    edgar/data/2074702/0001493152-26-057635.txt                                                
1-SA             OAK COMPANIES, INC.                                           2147706     20261221    edgar/data/2147706/0001213900-26-131460.txt                                                
rows: 4964 | counts: {'8-K': 213, '8-K/A': 5, 'NT 10-K': 0, 'NT 10-Q': 0, 'T-3': 1, 'SC TO-I': 1, 'SC TO-I/A': 7, '10-K': 6, '10-Q': 12, 'NT 20-F': 0, '25': 1, '15-12G': 2, '15-12B': 0}
   sample: T-3              MERCER INTERNATIONAL INC.                                     1333274     20261221    edgar/data/1333274/0001193125-26-505115.txt                                                
   sample: SC TO-I          Pomona Investment Fund                                        1616203     20261221    edgar/data/1616203/0001398344-26-022045.txt                                                

===== 2. SUBMISSIONS API =====
[200] https://data.sec.gov/submissions/CIK0001333274.json  (163,871 bytes)
top-level keys: ['cik', 'entityType', 'sic', 'sicDescription', 'ownerOrg', 'insiderTransactionForOwnerExists', 'insiderTransactionForIssuerExists', 'name', 'tickers', 'exchanges', 'ein', 'lei', 'description', 'website', 'investorWebsite', 'category', 'fiscalYearEnd', 'stateOfIncorporation', 'stateOfIncorporationDescription', 'addresses', 'phone', 'flags', 'formerNames', 'filings']
{'cik': '0001333274', 'name': 'MERCER INTERNATIONAL INC.', 'tickers': ['MERCQ'], 'exchanges': ['OTC'], 'sic': '2611', 'sicDescription': 'Pulp Mills', 'category': 'Accelerated filer', 'stateOfIncorporation': 'WA'}
filings.recent columns: ['accessionNumber', 'filingDate', 'reportDate', 'acceptanceDateTime', 'act', 'form', 'fileNumber', 'filmNumber', 'items', 'core_type', 'size', 'isXBRL', 'isInlineXBRL', 'isXBRLNumeric', 'primaryDocument', 'primaryDocDescription'] | rows: 1001
{'accessionNumber': '0001193125-26-501356', 'filingDate': '2026-12-17', 'reportDate': '2026-12-16', 'acceptanceDateTime': '2026-12-17T21:15:41.000Z', 'act': '34', 'form': '8-K', 'fileNumber': '000-51826', 'filmNumber': '261655937', 'items': '1.03,8.01,9.01', 'core_type': 'XBRL', 'size': 907853, 'isXBRL': 1, 'isInlineXBRL': 1, 'isXBRLNumeric': 0, 'primaryDocument': 'd188173d8k.htm', 'primaryDocDescription': '8-K'}
{'accessionNumber': '0001193125-26-465606', 'filingDate': '2026-11-17', 'reportDate': '2026-11-13', 'acceptanceDateTime': '2026-11-17T21:30:27.000Z', 'act': '34', 'form': '8-K', 'fileNumber': '000-51826', 'filmNumber': '261566642', 'items': '3.01,9.01', 'core_type': 'XBRL', 'size': 152809, 'isXBRL': 1, 'isInlineXBRL': 1, 'isXBRLNumeric': 0, 'primaryDocument': 'd169364d8k.htm', 'primaryDocDescription': '8-K'}
{'accessionNumber': '0001193125-26-454094', 'filingDate': '2026-11-10', 'reportDate': '2026-11-06', 'acceptanceDateTime': '2026-11-10T01:23:09.000Z', 'act': '34', 'form': '8-K', 'fileNumber': '000-51826', 'filmNumber': '261537561', 'items': '1.01,1.03,7.01,9.01', 'core_type': 'XBRL', 'size': 3157938, 'isXBRL': 1, 'isInlineXBRL': 1, 'isXBRLNumeric': 0, 'primaryDocument': 'd112556d8k.htm', 'primaryDocDescription': '8-K'}
{'accessionNumber': '0001193125-26-450001', 'filingDate': '2026-11-05', 'reportDate': '2026-11-05', 'acceptanceDateTime': '2026-11-05T21:33:23.000Z', 'act': '34', 'form': '8-K', 'fileNumber': '000-51826', 'filmNumber': '261527977', 'items': '2.02,9.01', 'core_type': 'XBRL', 'size': 1486111, 'isXBRL': 1, 'isInlineXBRL': 1, 'isXBRLNumeric': 0, 'primaryDocument': 'merc-20261029.htm', 'primaryDocDescription': '8-K'}
older files: [{'name': 'CIK0001333274-submissions-001.json', 'filingCount': 176, 'filingFrom': '2005-07-18', 'filingTo': '2009-08-24'}]

===== 3. FULL-TEXT SEARCH (efts) =====
[200] https://efts.sec.gov/LATEST/search-index?q=%22Item+1.03%22&forms=8-K&dateRange=custom&startdt=2026-12-14&enddt=2026-12-18  (13,930 bytes)
--- 8-K, q='Item 1.03' phrase: total={'value': 19, 'relation': 'eq'} returned=19 | top keys=['took', 'timed_out', '_shards', 'hits', 'aggregations', 'query']
hit keys: ['_index', '_id', '_score', '_source']
_source: {"ciks": ["0001347242"], "period_ending": "2026-11-24", "file_num": ["001-41575"], "display_names": ["LIPELLA PHARMACEUTICALS INC.  (CIK 0001347242)"], "xsl": null, "sequence": 1, "root_forms": ["8-K"], "file_date": "2026-12-15", "biz_states": ["PA"], "sics": ["2834"], "form": "8-K", "adsh": "0001753926-26-002420", "film_num": ["261647165"], "biz_locations": ["Pittsburgh, PA"], "file_type": "8-K", "ma_i_individual": null, "file_description": "8-K", "inc_states": ["DE"], "items": ["1.03", "3.03", "5.02", "9.01"]}
_id: 0001753926-26-002420:g086079_8k.htm
[200] https://efts.sec.gov/LATEST/search-index?forms=8-K&dateRange=custom&startdt=2026-12-14&enddt=2026-12-18  (67,612 bytes)
--- 8-K, NO q (does it list all 8-Ks with items?): total={'value': 1210, 'relation': 'eq'} returned=100 | top keys=['took', 'timed_out', '_shards', 'hits', 'aggregations', 'query']
hit keys: ['_index', '_id', '_score', '_source', 'sort']
_source: {"ciks": ["0002104052"], "period_ending": "2026-12-17", "file_num": ["001-43207"], "display_names": ["Enviri Corp  (NVRI)  (CIK 0002104052)"], "xsl": null, "sequence": 1, "root_forms": ["8-K"], "file_date": "2026-12-18", "biz_states": ["PA"], "sics": ["4953"], "form": "8-K", "adsh": "0002104052-26-000151", "film_num": ["261657877"], "biz_locations": ["Philadelphia, PA"], "file_type": "8-K", "ma_i_individual": null, "file_description": "8-K", "inc_states": ["DE"], "items": ["1.01", "9.01"]}
_id: 0002104052-26-000151:nvri-20261217.htm
[200] https://efts.sec.gov/LATEST/search-index?q=forbearance&forms=8-K&dateRange=custom&startdt=2026-12-14&enddt=2026-12-18  (42,005 bytes)
--- 8-K, q=forbearance: total={'value': 60, 'relation': 'eq'} returned=60 | top keys=['took', 'timed_out', '_shards', 'hits', 'aggregations', 'query']
hit keys: ['_index', '_id', '_score', '_source']
_source: {"ciks": ["0001006837"], "period_ending": "2026-12-18", "file_num": ["001-35210"], "display_names": ["INNOVATE Corp.  (VATE)  (CIK 0001006837)"], "xsl": null, "sequence": 1, "root_forms": ["8-K"], "file_date": "2026-12-18", "biz_states": ["NY"], "sics": ["3440"], "form": "8-K", "adsh": "0001006837-26-000147", "film_num": ["261660837"], "biz_locations": ["New York, NY"], "file_type": "8-K", "ma_i_individual": null, "file_description": "8-K", "inc_states": ["DE"], "items": ["1.01", "2.04"]}
_id: 0001006837-26-000147:hchc-20261218.htm
[200] https://efts.sec.gov/LATEST/search-index?q=%22substantial+doubt%22+%22going+concern%22&forms=10-K%2C10-Q&dateRange=custom&startdt=2026-12-14&enddt=2026-12-18  (32,860 bytes)
--- 10-K/10-Q going concern: total={'value': 50, 'relation': 'eq'} returned=50 | top keys=['took', 'timed_out', '_shards', 'hits', 'aggregations', 'query']
hit keys: ['_index', '_id', '_score', '_source']
_source: {"ciks": ["0001818550"], "period_ending": "2025-06-30", "file_num": ["333-248609"], "display_names": ["Incordex Corp.  (CIK 0001818550)"], "xsl": null, "sequence": 1, "root_forms": ["10-K"], "file_date": "2026-12-14", "biz_states": ["X0"], "sics": ["7200"], "form": "10-K", "adsh": "0001477932-26-007532", "film_num": ["261643522"], "biz_locations": ["Nuneaton, X0"], "file_type": "10-K", "ma_i_individual": null, "file_description": "FORM 10-K", "inc_states": ["NV"], "items": []}
_id: 0001477932-26-007532:incordex_10k.htm
[200] https://efts.sec.gov/LATEST/search-index?forms=NT+10-K%2CNT+10-Q&dateRange=custom&startdt=2026-12-14&enddt=2026-12-18  (15,879 bytes)
--- NT 10-K / NT 10-Q no q: total={'value': 20, 'relation': 'eq'} returned=20 | top keys=['took', 'timed_out', '_shards', 'hits', 'aggregations', 'query']
hit keys: ['_index', '_id', '_score', '_source', 'sort']
_source: {"ciks": ["0000082473"], "period_ending": "2026-10-31", "file_num": ["001-07062"], "display_names": ["INNSUITES HOSPITALITY TRUST  (IHT)  (CIK 0000082473)"], "xsl": null, "sequence": 1, "root_forms": ["NT 10-Q"], "file_date": "2026-12-16", "biz_states": ["AZ"], "sics": ["6798"], "form": "NT 10-Q", "adsh": "0001493152-26-057078", "film_num": ["261653068"], "biz_locations": ["Phoenix, AZ"], "file_type": "NT 10-Q", "ma_i_individual": null, "file_description": "NT 10-Q", "inc_states": ["OH"], "items": []}
_id: 0001493152-26-057078:formnt10-q.htm
[200] https://efts.sec.gov/LATEST/search-index?forms=T-3&dateRange=custom&startdt=2026-09-20&enddt=2026-12-18  (2,506 bytes)
--- T-3 no q (90d): total={'value': 2, 'relation': 'eq'} returned=2 | top keys=['took', 'timed_out', '_shards', 'hits', 'aggregations', 'query']
hit keys: ['_index', '_id', '_score', '_source', 'sort']
_source: {"ciks": ["0002157262"], "period_ending": null, "file_num": ["022-29129"], "display_names": ["Central Falls Detention Facility Corp  (CIK 0002157262)"], "xsl": null, "sequence": 1, "root_forms": ["T-3"], "file_date": "2026-10-13", "biz_states": ["RI"], "sics": ["8744"], "form": "T-3/A", "adsh": "0001104659-26-115548", "film_num": ["261457529"], "biz_locations": ["Central Falls, RI"], "file_type": "T-3/A", "ma_i_individual": null, "file_description": "T-3/A", "inc_states": ["RI"], "items": []}
_id: 0001104659-26-115548:tm2627344d1_t3a.htm
[200] https://efts.sec.gov/LATEST/search-index?forms=SC+TO-I&dateRange=custom&startdt=2026-09-20&enddt=2026-12-18  (67,349 bytes)
--- SC TO-I no q (90d): total={'value': 383, 'relation': 'eq'} returned=100 | top keys=['took', 'timed_out', '_shards', 'hits', 'aggregations', 'query']
hit keys: ['_index', '_id', '_score', '_source', 'sort']
_source: {"ciks": ["0002144472"], "period_ending": null, "file_num": ["005-96071"], "display_names": ["Carlyle Credit Solutions  (CIK 0002144472)"], "xsl": null, "sequence": 1, "root_forms": ["SC TO-I"], "file_date": "2026-12-18", "biz_states": ["NY"], "sics": [], "form": "SC TO-I", "adsh": "0002144472-26-000033", "film_num": ["261661295"], "biz_locations": ["New York, NY"], "file_type": "SC TO-I", "ma_i_individual": null, "file_description": "SC TO-I", "inc_states": [], "items": []}
_id: 0002144472-26-000033:cars_20261218xscto.htm
[200] https://efts.sec.gov/LATEST/search-index?q=%22going+concern%22&forms=10-K%2C10-Q&dateRange=custom&startdt=2026-11-01&enddt=2026-12-18&from=100&size=100  (61,479 bytes)
--- paging: from=100 size=100: total={'value': 1818, 'relation': 'eq'} returned=100 | top keys=['took', 'timed_out', '_shards', 'hits', 'aggregations', 'query']
hit keys: ['_index', '_id', '_score', '_source']
_source: {"ciks": ["0001440799"], "period_ending": "2026-10-31", "file_num": ["000-55831"], "display_names": ["MMEX Resources Corp  (MMEX)  (CIK 0001440799)"], "xsl": null, "sequence": 1, "root_forms": ["10-Q"], "file_date": "2026-12-10", "biz_states": ["TX"], "sics": ["7819"], "form": "10-Q", "adsh": "0001477932-26-007500", "film_num": ["261638731"], "biz_locations": ["Fort Stockton, TX"], "file_type": "10-Q", "ma_i_individual": null, "file_description": "FORM 10-Q", "inc_states": ["NV"], "items": []}
_id: 0001477932-26-007500:mmex_10q.htm
[200] https://efts.sec.gov/LATEST/search-index?q=%22going+concern%22&forms=10-K%2C10-Q&dateRange=custom&startdt=2026-11-01&enddt=2026-12-18&size=200  (61,102 bytes)
--- paging: size=200 honoured?: total={'value': 1818, 'relation': 'eq'} returned=100 | top keys=['took', 'timed_out', '_shards', 'hits', 'aggregations', 'query']
hit keys: ['_index', '_id', '_score', '_source']
_source: {"ciks": ["0001654948"], "period_ending": "2024-12-31", "file_num": ["333-207711"], "display_names": ["Hartman vREIT XXI, Inc.  (CIK 0001654948)"], "xsl": null, "sequence": 1, "root_forms": ["10-K"], "file_date": "2026-11-04", "biz_states": ["TX"], "sics": ["6798"], "form": "10-K/A", "adsh": "0001437749-26-034893", "film_num": ["261521684"], "biz_locations": ["Houston, TX"], "file_type": "10-K/A", "ma_i_individual": null, "file_description": "FORM 10-K/A", "inc_states": ["MD"], "items": []}
_id: 0001437749-26-034893:harv20261231_10ka.htm
[HTTP 500] https://efts.sec.gov/LATEST/search-index?q=%22going+concern%22&forms=10-K%2C10-Q&dateRange=custom&startdt=2026-01-01&enddt=2026-12-18&from=9900  b'{"message": "Internal server error"}'
[200] https://efts.sec.gov/LATEST/search-index?q=%22going+concern%22&forms=10-K%2C10-Q&dateRange=custom&startdt=2026-01-01&enddt=2026-12-18&from=10000  (1,169 bytes)
--- deep page from=10000: total=None returned=0 | top keys=['errorType', 'errorMessage', 'trace', 'requestId']
[200] https://efts.sec.gov/LATEST/search-index?q=%22Item+1.03%22&forms=8-K&dateRange=custom&startdt=2026-09-20&enddt=2026-12-18  (53,959 bytes)
   90d volume 8-K 1.03: {'value': 81, 'relation': 'eq'}
[200] https://efts.sec.gov/LATEST/search-index?q=%22Item+2.04%22&forms=8-K&dateRange=custom&startdt=2026-09-20&enddt=2026-12-18  (57,158 bytes)
   90d volume 8-K 2.04: {'value': 86, 'relation': 'eq'}
[200] https://efts.sec.gov/LATEST/search-index?q=%22Item+3.01%22&forms=8-K&dateRange=custom&startdt=2026-09-20&enddt=2026-12-18  (63,294 bytes)
   90d volume 8-K 3.01: {'value': 411, 'relation': 'eq'}
[HTTP 500] https://efts.sec.gov/LATEST/search-index?q=%22Item+4.02%22&forms=8-K&dateRange=custom&startdt=2026-09-20&enddt=2026-12-18  b'{"message": "Internal server error"}'
[200] https://efts.sec.gov/LATEST/search-index?q=%22Item+2.06%22&forms=8-K&dateRange=custom&startdt=2026-09-20&enddt=2026-12-18  (13,297 bytes)
   90d volume 8-K 2.06: {'value': 18, 'relation': 'eq'}
[200] https://efts.sec.gov/LATEST/search-index?q=forbearance+OR+%22restructuring+support+agreement%22+OR+%22waiver%22&forms=8-K&dateRange=custom&startdt=2026-09-20&enddt=2026-12-18  (66,184 bytes)
   90d volume 8-K forbearance|RSA|waiver: {'value': 6497, 'relation': 'eq'}
[HTTP 500] https://efts.sec.gov/LATEST/search-index?q=%22substantial+doubt%22+%22going+concern%22&forms=10-K%2C10-Q&dateRange=custom&startdt=2026-09-20&enddt=2026-12-18  b'{"message": "Internal server error"}'
[200] https://efts.sec.gov/LATEST/search-index?forms=NT+10-K%2CNT+10-Q&dateRange=custom&startdt=2026-09-20&enddt=2026-12-18  (68,101 bytes)
   90d volume NT: {'value': 347, 'relation': 'eq'}
[200] https://efts.sec.gov/LATEST/search-index?forms=8-K&dateRange=custom&startdt=2026-09-20&enddt=2026-12-18  (67,778 bytes)
   90d volume all 8-K: {'value': 10000, 'relation': 'gte'}

requests made: 25
```
