# WocconWaker

Woccon is a Catawban language, a distant relative of the Siouan languages, once spoken on the coastal plain of North Carolina. The only known list
of Woccon words was printed by John Lawson in 1709. This project gathers everything known about the language, works out how its
words were built, and uses that to help bring back words that were lost.

**See it live:** [woccon.austinserio.com](https://woccon.austinserio.com/panel/) has the dictionary, the rules, the comparison with Catawba, a chat page and the full credits.

This repository is the public copy of the project. It has the code, the approved words and rules, the sound clips, and every source we are free to share.
Of the 44 sources we use, 13 are [in this repository](#in-this-repository-13) and 31 are [held back](#held-back-31), mostly because they are in copyright.

## How it works

1. **Gather what is known.** We are building one database of every known Woccon word and grammar rule, each with its source. It starts with the words John Lawson printed in 1709 and the community's own word list. Nothing goes in because an AI guessed it.
2. **Take the words apart.** Using the known Woccon rules, we split the recorded words into their smallest meaningful pieces.
3. **Test the pieces against Catawba and Saraw.** Catawba is the closest known relative of Woccon, and Saraw is one of its dialects. Their records can support a piece or count against it. Their words are kept apart and are never offered as Woccon.
4. **Work back to the older language.** We compare how Catawba, Saraw and Woccon each changed over time. That lets us work back toward the older language they share, as far as Proto-Catawban where the evidence allows.
5. **Rebuild missing words.** The pieces, and the sound changes that made Woccon its own language, are then used to suggest words nobody wrote down. Each suggestion shows its reasons, its sources and what counts against it.
6. **Leave the decision to people.** AI helps read the old books and handwritten cards. Linguists and the community judge the pieces and the suggested words, and a suggestion stays marked as one until they do.

The voice on the sound clips is made by a computer from the community's pronunciation guide. It isn't a recording of a speaker.

## The people

- **Rebecca Fecher, language lead.** Rebecca stewards the language and guides where the work goes next. The English-Woccon word list and the pronunciation
  and grammar guide are Rebecca's work.
- **Corey Roberts, linguist.** Corey is Occaneechi, and a Siouan linguist who has done extensive work on Tutelo, including
  [A Grammar Sketch of Tutelo-Saponi](https://repository.arizona.edu/handle/10150/648661) (2020). Corey supports the Woccon revitalization group, has taught
  its members how Woccon is pronounced and advises on how words are built.
- **The Woccon revitalization group:** Chief Cheryl Cail of the Waccamaw, Chell Hatcher, Rebecca Fecher, Kevin Dyda, Austin Serio. An independent, community-led effort, not an official program of any tribe.
  The group's sessions helped shape the words and sounds taught here.
- **Austin Serio, technology.** Austin built the site, the Woccon chatbot on Messenger, and the tools that read the old sources and work out missing words.
  Austin also does some of the language work, guided by Rebecca.

### The speakers

We don't know the names of the Woccon speakers whose words Lawson wrote down. These speakers of Catawba shared the language with the people who recorded it.
Many other speakers were never named.

- **Esaw:** Robert Lee Harris (1867–1954. Spoke with Albert Gatschet and Frank Siebert). Chief Sam Blue (Margaret Brown's son. Spoke with Frank Speck and Frank Siebert). Susan Harris Owl (Also called Mrs. Samson Owl. Told Frank Speck the stories printed in 1913). John Brown (Gave Oscar Lieber the words printed in 1858). Ben Harris (Spoke with Truman Michelson in 1913). Billy Harris (Spoke with Truman Michelson in 1913).
- **Saraw:** Margaret Wiley Brown (1838–1922. Spoke with John Swanton and Frank Speck).
- **Saraw and Esaw:** Sally Brown Gordon (1865–1952. Margaret Brown's daughter. Spoke mostly Saraw. Worked with John Swanton, Frank Speck and Frank Siebert). John Brown, Jr. (Margaret Brown's son. Spoke with John Swanton and Frank Speck). Billy George (Spoke with Albert Gatschet in 1881). Taylor George (Spoke with Truman Michelson in 1913).
- **Dialect not recorded:** Nancy George, Nancy Harris, Lucinda Harris and Rhody Harris (Spoke with Albert Gatschet in 1881). Sarah Harris and Ep Harris (Spoke with Truman Michelson in 1913).

Dialects as given by Blair Rudes (*Catawba Phonemes*, 2003, p. 221) and in Frank Siebert's notes.

## What is here

| Folder | What it is |
|---|---|
| `woccon_language/` | Lawson's words (`dictionary.json`), the approved dictionary and rules with their citations (`dictionary_unified.json`, `rules_unified.json`), the word sets compared with Catawba (`cognate_sets/`) and the sound correspondences |
| `woccon_reconstruction/` | The word engine: takes words apart, lines them up with Catawba, and scores what the rules predict |
| `page_reread/` | Reading old scans with their phonetic marks intact: blind double readings, grading and review pages |
| `app.py`, `main.py`, `woccon_*.py` | The chatbot and language engine, with guards that stop it inventing words |
| `panel/`, `panel_api/` | The website: React front end, FastAPI back end |
| `cloudflare/` | The offline copy that answers when the main server is down |
| `data/pronunciation_audio/` | Sound clips |
| `data/ingest_sources/` | The 13 sources we can share, less the dictionary in the next row |
| `data/csd_2015/` | The Comparative Siouan Dictionary (CC BY 4.0) |
| `docs/` | How the parts work, starting with the [method](docs/RECONSTRUCTION_METHODOLOGY.md) |

## What isn't here

- **Sources in copyright**, and our typed readings of them. They are [listed below](#held-back-31), with a link where there is one, so you can find them yourself.
- **Frank Siebert's card file and Wes Taukchiray's dictionary.** They belong to the American Philosophical Society's collections and come with its terms.
- **The community's own documents.** What the group has approved for teaching is in the dictionary. Its working documents are the group's to share.
- **Words nobody has judged yet.** Suggested words, draft word parts and unreviewed Catawba words stay private until linguists and the community have looked at them.
- **Long passages quoted from the sources.** Each word and rule keeps its citation and page; the site shows the quoted lines beside them.
- **Which of Lawson's words are held back to test the engine**, so the answers stay out of AI training data.

The site, the chatbot and the dictionary all work without these. [Check our work](#check-our-work) lists the research steps you can rerun.

## Run it

You need Python 3.11 or later and Node 20.

```bash
pip install -r requirements.txt
cp .env.example .env
cd panel && npm install && npm run build && cd ..
python app.py             # http://localhost:8000/panel/
```

Before the first start, set these in `.env`, along with an AI provider:

```bash
JWT_SECRET=...                # any long random text
PANEL_ADMIN_PASSWORD=...      # your first sign-in
PANEL_IMPORT_COMMUNITY=true   # fills the new database with the approved words and rules
WOCCON_DICTIONARY_PATH=woccon_language/dictionary_unified.json
WOCCON_RULES_PATH=woccon_language/rules_unified.json
```

The AI can be a local model, Microsoft Foundry or Anthropic; `.env.example` explains each. More: [local development](LOCAL_DEV.md),
[the website](docs/CONTROL_PANEL.md), [sound clips](docs/PRONUNCIATION_AUDIO.md), [reading scans](docs/PAGE_REREAD.md).

## Check our work

These steps run on the files in this repository alone:

```bash
# cut a page of an old scan into the enlarged strips our readers work from
python scripts/page_reread.py prepare --pdf data/ingest_sources/Swanton-CatawbaNotes-1918.pdf --sheet swanton1918 --run data/page_reread/try --pages 3
# line up the Woccon and Catawba word pairs, sound by sound
python scripts/align_cognate_pairs.py
# count how Lawson spelled each sound
python -m woccon_reconstruction.lawson_spelling
# pull the Catawba and Woccon entries from the Comparative Siouan Dictionary (all but the editors' comments, which come from its website)
python scripts/build_csd_extract.py
```

The steps that look up evidence for a suggested word also need our readings of held-back sources, so they won't run here. For those, each word and rule names its source
and page, so you can check it against the book.

## Sources

All 44 sources the project draws on, split by whether the file is here. We're grateful to everyone who recorded, studied and kept these words. Being listed here doesn't
mean an author has endorsed this project.

### In this repository (13)

These are out of copyright in the United States or openly licensed, so the files are here.

- John Lawson (1709). *A New Voyage to Carolina*. London. Typed text of the 1709 printing. **Out of copyright.** File: [Lawson-NewVoyageToCarolina-1709.pdf](data/ingest_sources/Lawson-NewVoyageToCarolina-1709.pdf).
- Benjamin Smith Barton (1798). *New Views of the Origin of the Tribes and Nations of America*. The scan is the 1797 printing. **Out of copyright.** File: [Barton-NewViews-1797.pdf](data/ingest_sources/Barton-NewViews-1797.pdf) ([where it came from](https://archive.org/details/newviewsoforigin01bart)).
- Robert Mills (1826). *Statistics of South Carolina*. **Out of copyright.** File: [Mills-StatisticsOfSouthCarolina-1826.pdf](data/ingest_sources/Mills-StatisticsOfSouthCarolina-1826.pdf) ([where it came from](https://archive.org/details/statisticsofsout00mill)).
- Albert Gallatin (1836). *A Synopsis of the Indian Tribes*. Archaeologia Americana 2, with Miller's Catawba words. The whole of *Archaeologia Americana* 2. **Out of copyright.** File: [Gallatin-SynopsisOfTheIndianTribes-1836.pdf](data/ingest_sources/Gallatin-SynopsisOfTheIndianTribes-1836.pdf) ([where it came from](https://archive.org/details/archaeologiaamer2183amer)).
- Oscar M. Lieber (1858). *Vocabulary of the Catawba Language*. **Out of copyright.** File: [Lieber-VocabularyOfTheCatawbaLanguage-1858.pdf](data/ingest_sources/Lieber-VocabularyOfTheCatawbaLanguage-1858.pdf) ([where it came from](https://archive.org/details/vocabularyofcata00liebrich)).
- Albert S. Gatschet (1900). *Grammatic Sketch of the Catawba Language*. American Anthropologist 2(3):527–549. Scan from JSTOR, with its download stamps taken off. **Out of copyright.** File: [Gatschet-GrammaticSketch-1900.pdf](data/ingest_sources/Gatschet-GrammaticSketch-1900.pdf) ([where it came from](https://www.jstor.org/stable/658966)).
- Frank G. Speck (1913). *Some Catawba Texts and Folk-Lore*. Journal of American Folk-Lore 26:319–330. Scan from JSTOR's free Early Journal Content. **Out of copyright.** File: [Speck-SomeCatawbaTexts-1913.pdf](data/ingest_sources/Speck-SomeCatawbaTexts-1913.pdf) ([where it came from](https://archive.org/details/jstor-534395)).
- John R. Swanton (1918). *Catawba Notes*. Journal of the Washington Academy of Sciences 8(19):623–629. The whole journal issue. **Out of copyright.** File: [Swanton-CatawbaNotes-1918.pdf](data/ingest_sources/Swanton-CatawbaNotes-1918.pdf) ([where it came from](https://archive.org/details/sim_washington-academy-of-sciences-journal_1918-11-19_8_19)).
- Samiron Dutta and David Kaufman (2020). *Another Catawba Lexicon*. Proceedings of the 39th Siouan and Caddoan Languages Conference. **[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).** File: [Dutta-Kaufman-AnotherCatawbaLexicon-2020.pdf](data/ingest_sources/Dutta-Kaufman-AnotherCatawbaLexicon-2020.pdf) ([where it came from](http://www.siouan.org/proceedings/sclc39/)).
- Paul H. Voorhis (1984). *Catawba Morphology in the Texts of Frank Speck and of Matthews and Red Thunder Cloud*. Kansas Working Papers in Linguistics 9:1–29. **[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).** File: [Voorhis-CatawbaMorphology-1984.pdf](data/ingest_sources/Voorhis-CatawbaMorphology-1984.pdf) ([where it came from](https://journals.ku.edu/kwpl/article/view/17877)).
- Robert L. Rankin and others, eds. (2015). [Comparative Siouan Dictionary](https://csd.clld.org). **[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).** File: [`data/csd_2015/`](data/csd_2015/).
- Catherine Rudin and Bryan J. Gordon, eds. *Advances in the Study of Siouan Languages and Linguistics*. Studies in Diversity Linguistics 10, Language Science Press. © 2016, the authors. **[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).** File: [Rudin-Gordon-AdvancesInSiouan-2016.pdf](data/ingest_sources/Rudin-Gordon-AdvancesInSiouan-2016.pdf) ([where it came from](https://langsci-press.org/)).
- James Mooney (1894). *The Siouan Tribes of the East*. Bureau of Ethnology Bulletin 22. **Out of copyright.** File: [Mooney-SiouanTribesOfTheEast-1894.pdf](data/ingest_sources/Mooney-SiouanTribesOfTheEast-1894.pdf).

### Held back (31)

We worked from these, but can't share the files. Citations in the dictionary and rules give the page, so you can check them against your own copy.

**In copyright (24)**

- Richard T. Carter (1980). *The Woccon Language of North Carolina: Its Genetic Affiliations and Historical Significance*. International Journal of American Linguistics 46(3):170–182. [Find it online](https://www.jstor.org/stable/1264735).
- Blair A. Rudes (1985). *The Universal versus the Particular, and the Case of Woccon Number Words*. International Journal of American Linguistics 51(4):566–568. [Find it online](https://www.jstor.org/stable/1265346).
- Blair A. Rudes (2000). *Resurrecting Coastal Catawban: The Reconstituted Phonology and Morphology of the Woccon Language*. Southern Journal of Linguistics.
- Frank G. Speck (1934). *Catawba Texts*. Its copyright may have lapsed; until that is confirmed we treat it as in copyright. [Find it online](https://catalog.hathitrust.org/Record/001232128).
- Frank G. Speck (1939). *Catawba Religious Beliefs, Mortuary Customs, and Dances*. Primitive Man 12(2):21–57. [Find it online](https://www.jstor.org/stable/3316471).
- Frank G. Speck and C. E. Schaeffer (1942). *Catawba Kinship and Social Organization*. American Anthropologist 44(4). [Find it online](https://www.jstor.org/stable/663308).
- G. Hubert Matthews and Red Thunder Cloud (1967). *Catawba Texts*. International Journal of American Linguistics 33(1):7–24. [Find it online](https://www.jstor.org/stable/1264024).
- Kathleen D. Shea (1984). *A Catawba Lexicon*. MA thesis, University of Kansas.
- Frank T. Siebert, Jr. (1945). *Linguistic Classification of Catawba, Parts I and II*. International Journal of American Linguistics 11(2):100–104 and 11(4):211–218. [Part 1 online](https://www.jstor.org/stable/1263081) and [Part 2 online](https://www.jstor.org/stable/1262982).
- Blair A. Rudes (2003). *Catawba Phonemes*. In Rudes and Costa, eds., Essays in Algonquian, Catawban, and Siouan Linguistics in Memory of Frank T. Siebert, Jr.
- Paul H. Voorhis (2003). *Notes on Catawba Syntax*. In the same volume.
- Martha Young and Frank T. Siebert, Jr. (2003). *Catawba Onomastics*. In the same volume.
- Blair A. Rudes (2004). *Place Names of Cofitachequi*. Anthropological Linguistics 46(4):359–426. [Find it online](https://www.jstor.org/stable/30029015).
- Blair A. Rudes (2004). *Pre-Columbian Links to the Caribbean: Evidence Connecting Cusabo to Taino*.
- George F. Aubin (2004). *Review of Essays in Algonquian, Catawban, and Siouan Linguistics*. Anthropological Linguistics. [Find it online](https://www.jstor.org/stable/30029030).
- John E. Koontz (1983). *Siouan Syncopating \*r-Stems*. Proceedings of the Second Siouan Languages Conference, 1982.
- Thaddeus C. Grimm (1987). *A Comparison of Catawba with Biloxi, Mandan, and Dakota*. International Journal of American Linguistics 53(2):175–182. [Find it online](https://www.jstor.org/stable/1265143).
- Robert L. Rankin, Richard T. Carter and A. Wesley Jones (1997). *Proto-Siouan Phonology and Grammar*.
- Giulia Oliverio and Robert L. Rankin (2003). *Sub-grouping of the Virginia Siouan Languages*. In Rudes and Costa, eds., Essays in Algonquian, Catawban, and Siouan Linguistics in Memory of Frank T. Siebert, Jr.
- Edwin Ko (2023). *Studies in Crow Linguistics: Documentation, Grammar, and History*. Dissertation, UC Berkeley. [Find it online](https://escholarship.org/uc/item/8xn8h1xr).
- William C. Sturtevant (1958). *Siouan Languages in the East*. American Anthropologist 60(4):738–743. [Find it online](https://www.jstor.org/stable/665680).
- Blair A. Rudes, Thomas J. Blumer and J. Alan May (2004). *Catawba and Neighboring Groups*. Handbook of North American Indians 14:301–318.
- Ives Goddard (2005). *The Indigenous Languages of the Southeast*. Anthropological Linguistics 47(1). [Find it online](https://www.jstor.org/stable/25132315).
- Linda Yamane. *New Life for a Lost Language*. On bringing back Rumsien Ohlone.

**Archive papers, shared on the archive's terms (2)**

- Frank T. Siebert, Jr. (1941–51). [Catawba Card File, with his notes and vocabularies](https://diglib.amphilsoc.org/node/734373). Frank T. Siebert Papers, Mss.Ms.Coll.97, American Philosophical Society.
- Wes Taukchiray. *Catawba dictionary, gathered from earlier collectors*. Frank T. Siebert Papers, Mss.Ms.Coll.97, American Philosophical Society.

**The community's own documents, which are the group's to share (5)**

- Rebecca Fecher. *English-Woccon word list*. With the Woccon revitalization group.
- Rebecca Fecher. *Woccon pronunciation and grammar guide*.
- Rebecca Fecher (2026). *New words, endings and phrases, with the reasons for each*.
- Woccon revitalization group. *Documentation of Woccon words and sound comparisons*.
- Woccon revitalization group. *Woccon/Waccamaw documentation: names and records since 1521*.

## Using this work

The code is under the [MIT License](LICENSE). The license covers the code only, not the language material: the word lists, rules, community spellings
and sound guides. The Comparative Siouan Dictionary is CC BY 4.0. Please credit
Rebecca Fecher and the Woccon revitalization group when you use the community's words.

Catawba is the language of the Catawba Nation. Catawba and Saraw words appear here only as evidence, always marked as such, and are never offered as Woccon.

If something here is yours and shouldn't be, or a credit is wrong, please open an issue and it will be put right.
