/** Every source the site draws on, by name. Add a source here when it comes into use. */
export type CreditSource = { who: string; year?: string; title: string; where?: string; href?: string };
export type SourceGroup = { title: string; about?: string; sources: CreditSource[] };

const SIEBERT_PAPERS = "Frank T. Siebert Papers, Mss.Ms.Coll.97, American Philosophical Society";
const MEMOIR_16 =
  "in Rudes and Costa, eds., Essays in Algonquian, Catawban, and Siouan Linguistics in Memory of Frank T. Siebert, Jr.";

export const SOURCE_GROUPS: SourceGroup[] = [
  {
    title: "The Woccon record",
    about: "John Lawson's list, printed in 1709, is the only Woccon word list known. The others explain it.",
    sources: [
      { who: "John Lawson", year: "1709", title: "A New Voyage to Carolina", where: "London" },
      {
        who: "Richard T. Carter",
        year: "1980",
        title: "The Woccon Language of North Carolina: Its Genetic Affiliations and Historical Significance",
        where: "International Journal of American Linguistics 46(3):170–182",
      },
      {
        who: "Blair A. Rudes",
        year: "1985",
        title: "The Universal versus the Particular, and the Case of Woccon Number Words",
        where: "International Journal of American Linguistics 51(4):566–568",
      },
      {
        who: "Blair A. Rudes",
        year: "2000",
        title: "Resurrecting Coastal Catawban: The Reconstituted Phonology and Morphology of the Woccon Language",
        where: "Southern Journal of Linguistics",
      },
    ],
  },
  {
    title: "The community's own work",
    sources: [
      { who: "Rebecca Fecher", title: "English-Woccon word list", where: "with the Woccon revitalization group" },
      { who: "Rebecca Fecher", title: "Woccon pronunciation and grammar guide" },
      { who: "Rebecca Fecher", year: "2026", title: "New words, endings and phrases, with the reasons for each" },
      { who: "Woccon revitalization group", title: "Documentation of Woccon words and sound comparisons" },
      { who: "Woccon revitalization group", title: "Woccon/Waccamaw documentation: names and records since 1521" },
    ],
  },
  {
    title: "Catawba words and texts",
    sources: [
      { who: "Benjamin Smith Barton", year: "1798", title: "New Views of the Origin of the Tribes and Nations of America" },
      { who: "Robert Mills", year: "1826", title: "Statistics of South Carolina" },
      {
        who: "Albert Gallatin",
        year: "1836",
        title: "A Synopsis of the Indian Tribes",
        where: "Archaeologia Americana 2, with Miller's Catawba words",
      },
      { who: "Oscar M. Lieber", year: "1858", title: "Vocabulary of the Catawba Language" },
      {
        who: "Albert S. Gatschet",
        year: "1900",
        title: "Grammatic Sketch of the Catawba Language",
        where: "American Anthropologist 2(3):527–549",
      },
      {
        who: "Frank G. Speck",
        year: "1913",
        title: "Some Catawba Texts and Folk-Lore",
        where: "Journal of American Folk-Lore 26:319–330",
      },
      {
        who: "John R. Swanton",
        year: "1918",
        title: "Catawba Notes",
        where: "Journal of the Washington Academy of Sciences 8(19):623–629",
      },
      { who: "Frank G. Speck", year: "1934", title: "Catawba Texts" },
      {
        who: "Frank G. Speck",
        year: "1939",
        title: "Catawba Religious Beliefs, Mortuary Customs, and Dances",
        where: "Primitive Man 12(2):21–57",
      },
      {
        who: "Frank G. Speck and C. E. Schaeffer",
        year: "1942",
        title: "Catawba Kinship and Social Organization",
        where: "American Anthropologist 44(4)",
      },
      {
        who: "Frank T. Siebert, Jr.",
        year: "1941–51",
        title: "Catawba Card File, with his notes and vocabularies",
        where: SIEBERT_PAPERS,
        href: "https://diglib.amphilsoc.org/node/734373",
      },
      {
        who: "G. Hubert Matthews and Red Thunder Cloud",
        year: "1967",
        title: "Catawba Texts",
        where: "International Journal of American Linguistics 33(1):7–24",
      },
      { who: "Wes Taukchiray", title: "Catawba dictionary, gathered from earlier collectors", where: SIEBERT_PAPERS },
      { who: "Kathleen D. Shea", year: "1984", title: "A Catawba Lexicon", where: "MA thesis, University of Kansas" },
      {
        who: "Samiron Dutta and David Kaufman",
        year: "2020",
        title: "Another Catawba Lexicon",
        where: "Proceedings of the 39th Siouan and Caddoan Languages Conference",
      },
    ],
  },
  {
    title: "Catawba sounds and grammar",
    sources: [
      {
        who: "Frank T. Siebert, Jr.",
        year: "1945",
        title: "Linguistic Classification of Catawba, Parts I and II",
        where: "International Journal of American Linguistics 11(2):100–104 and 11(4):211–218",
      },
      {
        who: "Paul H. Voorhis",
        year: "1984",
        title: "Catawba Morphology in the Texts of Frank Speck and of Matthews and Red Thunder Cloud",
        where: "Kansas Working Papers in Linguistics 9:1–29",
      },
      { who: "Blair A. Rudes", year: "2003", title: "Catawba Phonemes", where: MEMOIR_16 },
      { who: "Paul H. Voorhis", year: "2003", title: "Notes on Catawba Syntax", where: "in the same volume" },
      { who: "Martha Young and Frank T. Siebert, Jr.", year: "2003", title: "Catawba Onomastics", where: "in the same volume" },
      {
        who: "Blair A. Rudes",
        year: "2004",
        title: "Place Names of Cofitachequi",
        where: "Anthropological Linguistics 46(4):359–426",
      },
      { who: "Blair A. Rudes", year: "2004", title: "Pre-Columbian Links to the Caribbean: Evidence Connecting Cusabo to Taino" },
      {
        who: "George F. Aubin",
        year: "2004",
        title: "Review of Essays in Algonquian, Catawban, and Siouan Linguistics",
        where: "Anthropological Linguistics",
      },
    ],
  },
  {
    title: "The wider Siouan family",
    sources: [
      {
        who: "John E. Koontz",
        year: "1983",
        title: "Siouan Syncopating *r-Stems",
        where: "Proceedings of the Second Siouan Languages Conference, 1982",
      },
      {
        who: "Thaddeus C. Grimm",
        year: "1987",
        title: "A Comparison of Catawba with Biloxi, Mandan, and Dakota",
        where: "International Journal of American Linguistics 53(2):175–182",
      },
      { who: "Robert L. Rankin, Richard T. Carter and A. Wesley Jones", year: "1997", title: "Proto-Siouan Phonology and Grammar" },
      {
        who: "Giulia Oliverio and Robert L. Rankin",
        year: "2003",
        title: "Sub-grouping of the Virginia Siouan Languages",
        where: MEMOIR_16,
      },
      {
        who: "Robert L. Rankin and others, eds.",
        year: "2015",
        title: "Comparative Siouan Dictionary",
        where: "CC BY 4.0",
        href: "https://csd.clld.org",
      },
      {
        who: "Catherine Rudin and Bryan J. Gordon, eds.",
        title: "Advances in the Study of Siouan Languages and Linguistics",
        where: "Studies in Diversity Linguistics 10, Language Science Press",
      },
      { who: "Edwin Ko", year: "2023", title: "Studies in Crow Linguistics: Documentation, Grammar, and History", where: "dissertation, UC Berkeley" },
    ],
  },
  {
    title: "Peoples and history",
    sources: [
      { who: "James Mooney", year: "1894", title: "The Siouan Tribes of the East", where: "Bureau of Ethnology Bulletin 22" },
      {
        who: "William C. Sturtevant",
        year: "1958",
        title: "Siouan Languages in the East",
        where: "American Anthropologist 60(4):738–743",
      },
      {
        who: "Blair A. Rudes, Thomas J. Blumer and J. Alan May",
        year: "2004",
        title: "Catawba and Neighboring Groups",
        where: "Handbook of North American Indians 14:301–318",
      },
      {
        who: "Ives Goddard",
        year: "2005",
        title: "The Indigenous Languages of the Southeast",
        where: "Anthropological Linguistics 47(1)",
      },
      { who: "Linda Yamane", title: "New Life for a Lost Language", where: "on bringing back Rumsien Ohlone" },
    ],
  },
];
