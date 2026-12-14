import { useEffect, useMemo, useRef, useState } from "react";

const translations = {
  hu: {
    tagline: "A Tisza Párt programjának nyomon követése",
    heroKicker: "A TISZA programjának nyilvános követése",
    heroTitle: "Ígéretekből\nmérhető vállalások.",
    heroText:
      "AI-val feldolgoztuk a teljes programot, és azonosítottuk a mérhető vállalásokat. A híreket AI-val elemezzük, hogy frissítsük a vállalások státuszát.",
    readManifesto: "Olvasd el a teljes programot",
    explore: "Vállalások böngészése",
    methodology: "Hogyan készül?",
    overview: "A program egy helyen",
    overviewText:
      "Keresd meg a vállalást, nézd meg a hozzá kapcsolt hírt és az idézett bizonyítékot.",
    total: "Összes vállalás",
    done: "Teljesítve",
    inProgress: "Folyamatban",
    notFound: "Nincs igazolt hír",
    actionReported: "találtunk hozzá kapcsolódó hírt",
    listTitle: "Minden vállalás",
    listCount: "találat",
    searchLabel: "Keresés a vállalások között",
    searchPlaceholder: "Keress témára vagy kifejezésre…",
    all: "Mind",
    section: "Fejezet",
    everySection: "Minden fejezet",
    page: "oldal",
    source: "Forrás",
    evidence: "Kapcsolódó idézet",
    openSource: "Cikk megnyitása",
    noSource: "Ehhez a vállaláshoz még nem találtunk igazolható hírt.",
    noResults: "Nincs ilyen vállalás",
    noResultsText: "Próbálj másik keresőkifejezést vagy szűrőt.",
    loading: "A vállalások betöltése…",
    loadError: "Nem sikerült betölteni az adatokat.",
    aboutLabel: "Átlátható követés",
    aboutTitle: "A státusz nem helyettesíti az ellenőrzést.",
    aboutText:
      "AI-val dolgoztuk fel a teljes programot, hogy azonosítsuk a mérhető vállalásokat. Ezután AI elemzi a nyilvános hírcikkeket, és ezek alapján frissítjük a státuszokat és a kapcsolódó bizonyítékokat. Az értékelés gépi segítséggel készül; ellenőrizd az eredeti cikket.",
    footer: "Független, adatvezérelt követőprojekt.",
    updated: "Adatfrissítés",
    language: "English",
    statusDone: "Teljesítve",
    statusProgress: "Folyamatban",
    statusNotFound: "Nincs igazolt hír",
  },
  en: {
    tagline: "Public tracking of the Tisza Party programme",
    heroKicker: "Public tracking of the TISZA programme",
    heroTitle: "From promises\nto measurable action.",
    heroText:
      "We used AI to process the full programme and identify measurable commitments. We use AI to analyse news articles and update their statuses.",
    readManifesto: "Read the full programme",
    explore: "Explore commitments",
    methodology: "How it works",
    overview: "The programme, in one place",
    overviewText:
      "Find a commitment, see the news linked to it, and read the quoted evidence.",
    total: "Total commitments",
    done: "Completed",
    inProgress: "In progress",
    notFound: "No verified report",
    actionReported: "have related coverage",
    listTitle: "All commitments",
    listCount: "results",
    searchLabel: "Search commitments",
    searchPlaceholder: "Search a topic or phrase…",
    all: "All",
    section: "Section",
    everySection: "Every section",
    page: "page",
    source: "Source",
    evidence: "Related quote",
    openSource: "Open article",
    noSource: "No verifiable news has been linked to this commitment yet.",
    noResults: "No commitments found",
    noResultsText: "Try a different search term or filter.",
    loading: "Loading commitments…",
    loadError: "Could not load the data.",
    aboutLabel: "Transparent tracking",
    aboutTitle: "A status is not a substitute for verification.",
    aboutText:
      "We used AI to process the full programme and identify measurable commitments. AI analyses public news articles to update statuses and supporting evidence. These are machine-assisted assessments; check the original article before drawing conclusions.",
    footer: "An independent, data-driven tracking project.",
    updated: "Data updated",
    language: "Magyar",
    statusDone: "Completed",
    statusProgress: "In progress",
    statusNotFound: "No verified report",
  },
};

const statusOrder = { done: 0, in_progress: 1, not_found: 2 };

function normalizeText(value) {
  return value
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLocaleLowerCase();
}

function formatDate(value, language) {
  if (!value) return "";
  return new Intl.DateTimeFormat(language === "hu" ? "hu-HU" : "en-GB", {
    year: "numeric",
    month: "short",
    day: "numeric",
  }).format(new Date(`${value}T12:00:00`));
}

function statusLabel(status, text) {
  if (status === "done") return text.statusDone;
  if (status === "in_progress") return text.statusProgress;
  return text.statusNotFound;
}

function App() {
  const [language, setLanguage] = useState("hu");
  const [promises, setPromises] = useState([]);
  const [generatedAt, setGeneratedAt] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [query, setQuery] = useState("");
  const [activeStatus, setActiveStatus] = useState("all");
  const [activeSection, setActiveSection] = useState("all");
  const searchInputRef = useRef(null);
  const text = translations[language];

  useEffect(() => {
    const handleShortcut = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", handleShortcut);
    return () => window.removeEventListener("keydown", handleShortcut);
  }, []);

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  useEffect(() => {
    fetch("/promises.json")
      .then((response) => {
        if (!response.ok) throw new Error(`Data request failed: ${response.status}`);
        return response.json();
      })
      .then((data) => {
        setPromises(data.promises);
        setGeneratedAt(data.generatedAt);
      })
      .catch((error) => {
        setLoadError(error instanceof Error ? error.message : String(error));
      })
      .finally(() => setLoading(false));
  }, []);

  const counts = useMemo(
    () =>
      promises.reduce(
        (result, promise) => {
          result[promise.status] += 1;
          return result;
        },
        { done: 0, in_progress: 0, not_found: 0 },
      ),
    [promises],
  );

  const sections = useMemo(
    () =>
      [...new Set(promises.map((promise) => promise.section))].sort((a, b) =>
        a.localeCompare(b, "en", { numeric: true }),
      ),
    [promises],
  );

  const filteredPromises = useMemo(() => {
    const needle = normalizeText(query.trim());
    return promises
      .filter((promise) => activeStatus === "all" || promise.status === activeStatus)
      .filter((promise) => activeSection === "all" || promise.section === activeSection)
      .filter((promise) => {
        if (!needle) return true;
        return normalizeText(
          `${promise.quoteHu} ${promise.quoteEn} ${promise.section} ${promise.page}`,
        ).includes(needle);
      })
      .sort(
        (a, b) =>
          statusOrder[a.status] - statusOrder[b.status] ||
          a.section.localeCompare(b.section, "en", { numeric: true }) ||
          a.id - b.id,
      );
  }, [activeSection, activeStatus, promises, query]);

  const progress = promises.length
    ? Math.round(((counts.done + counts.in_progress) / promises.length) * 100)
    : 0;
  const updatedDate = generatedAt
    ? new Intl.DateTimeFormat(language === "hu" ? "hu-HU" : "en-GB", {
        dateStyle: "medium",
      }).format(new Date(generatedAt))
    : null;

  const filters = [
    { id: "all", label: text.all, count: promises.length },
    { id: "done", label: text.done, count: counts.done },
    { id: "in_progress", label: text.inProgress, count: counts.in_progress },
    { id: "not_found", label: text.notFound, count: counts.not_found },
  ];

  return (
    <>
      <header className="site-header">
        <a className="brand" href="#top" aria-label="Tisza Párt Ígéretfigyelő — főoldal">
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none">
              <path d="M2 6.5c4.8 0 4.8-3 9.6-3s4.8 3 10.4 3" />
              <path d="M2 12c4.8 0 4.8-3 9.6-3s4.8 3 10.4 3" />
              <path d="M2 17.5c4.8 0 4.8-3 9.6-3s4.8 3 10.4 3" />
            </svg>
          </span>
          <span>
            <strong>Tisza Párt Ígéretfigyelő</strong>
            <small>{text.tagline}</small>
          </span>
        </a>
        <nav className="header-actions" aria-label="Fő navigáció">
          <a className="nav-link" href="#promises">{text.overview}</a>
          <a className="nav-link" href="#about">{text.methodology}</a>
          <button
            className="language-toggle"
            type="button"
            onClick={() => setLanguage(language === "hu" ? "en" : "hu")}
            aria-label={`Switch language to ${text.language}`}
          >
            <span className="language-dot" />
            {text.language}
          </button>
        </nav>
      </header>

      <main id="top">
        <section className="hero">
          <svg className="hero-waves" viewBox="0 0 1440 160" preserveAspectRatio="none" aria-hidden="true">
            <path className="wave-fill" d="M0 112c215 12 275-48 500-34s300 62 510 37 270-52 430-30v75H0z" />
            <path className="wave-line" d="M0 112c215 12 275-48 500-34s300 62 510 37 270-52 430-30" />
          </svg>
          <div className="hero-content">
            <p className="eyebrow"><span />{text.heroKicker}</p>
            <h1>{text.heroTitle}</h1>
            <p className="hero-description">{text.heroText}</p>
            <a
              className="manifesto-link"
              href="https://magyartisza.hu/program"
              target="_blank"
              rel="noreferrer"
            >
              {text.readManifesto}<span aria-hidden="true">↗</span>
            </a>
            <div className="hero-actions">
              <a className="button button-primary" href="#promises">
                {text.explore}<span aria-hidden="true">↘</span>
              </a>
              <a className="button button-quiet" href="#about">{text.methodology}</a>
            </div>
          </div>
          <div className="hero-aside" aria-label={text.total}>
            <span className="aside-label">{text.total}</span>
            <strong>{loading ? "—" : promises.length.toLocaleString(language === "hu" ? "hu-HU" : "en-GB")}</strong>
            <span className="aside-caption">{text.overview}</span>
            <div className="aside-rule"><i style={{ width: `${progress}%` }} /></div>
            <span className="aside-footnote">{progress}% · {text.actionReported}</span>
          </div>
          <div className="hero-bottom">
            <span>01 / 04</span>
            <span>{text.overview}</span>
            <span className="scroll-cue">SCROLL <b>↓</b></span>
          </div>
        </section>

        <section className="overview-section" id="promises">
          <div className="section-heading">
            <div>
              <p className="section-kicker">01 — {text.overview}</p>
              <h2>{text.listTitle}<span className="heading-period">.</span></h2>
              <p className="section-intro">{text.overviewText}</p>
            </div>
            <div className="updated-note">
              <span className="live-dot" />
              {text.updated}: {updatedDate || "—"}
            </div>
          </div>

          <div className="stats-row" aria-label={text.overview}>
            <div className="stat-card stat-total">
              <span className="stat-label">{text.total}</span>
              <strong>{loading ? "—" : promises.length.toLocaleString(language === "hu" ? "hu-HU" : "en-GB")}</strong>
              <span className="stat-mark">/ 100%</span>
            </div>
            <div className="stat-card stat-done">
              <span className="stat-label">{text.done}</span>
              <strong>{loading ? "—" : counts.done}</strong>
              <span className="stat-mark"><i /> {text.statusDone}</span>
            </div>
            <div className="stat-card stat-progress">
              <span className="stat-label">{text.inProgress}</span>
              <strong>{loading ? "—" : counts.in_progress}</strong>
              <span className="stat-mark"><i /> {text.statusProgress}</span>
            </div>
            <div className="stat-card stat-unreported">
              <span className="stat-label">{text.notFound}</span>
              <strong>{loading ? "—" : counts.not_found}</strong>
              <span className="stat-mark"><i /> {text.statusNotFound}</span>
            </div>
          </div>

          <div className="tracker-toolbar">
            <div className="search-wrap">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <circle cx="10.8" cy="10.8" r="6.8" />
                <path d="m16 16 4.5 4.5" />
              </svg>
              <input
                ref={searchInputRef}
                type="search"
                aria-label={text.searchLabel}
                placeholder={text.searchPlaceholder}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
              <kbd>⌘ K</kbd>
            </div>
            <label className="section-select">
              <span>{text.section}</span>
              <select value={activeSection} onChange={(event) => setActiveSection(event.target.value)}>
                <option value="all">{text.everySection}</option>
                {sections.map((section) => <option key={section} value={section}>{section}</option>)}
              </select>
              <span className="select-chevron" aria-hidden="true">⌄</span>
            </label>
          </div>

          <div className="filter-row" role="group" aria-label={text.listTitle}>
            {filters.map((filter) => (
              <button
                className={`filter-button ${activeStatus === filter.id ? "is-active" : ""}`}
                key={filter.id}
                type="button"
                aria-pressed={activeStatus === filter.id}
                onClick={() => setActiveStatus(filter.id)}
              >
                {filter.label}<span>{filter.count}</span>
              </button>
            ))}
            <span className="result-count">
              {filteredPromises.length.toLocaleString(language === "hu" ? "hu-HU" : "en-GB")} {text.listCount}
            </span>
          </div>

          {loading && <p className="state-message">{text.loading}</p>}
          {loadError && (
            <p className="state-message state-error" role="alert">
              {text.loadError} {loadError}
            </p>
          )}
          {!loading && !loadError && filteredPromises.length === 0 && (
            <div className="empty-state">
              <span className="empty-icon">⌕</span>
              <h3>{text.noResults}</h3>
              <p>{text.noResultsText}</p>
            </div>
          )}
          {!loading && !loadError && filteredPromises.length > 0 && (
            <div className="promise-grid">
              {filteredPromises.map((promise, index) => (
                <article
                  className={`promise-card status-${promise.status}`}
                  key={promise.id}
                  style={{ "--card-index": index % 12 }}
                >
                  <div className="card-topline">
                    <span className="promise-section">{promise.section} <span>·</span> {text.page} {promise.page}</span>
                    <span className={`status-pill pill-${promise.status}`}>
                      <i />{statusLabel(promise.status, text)}
                    </span>
                  </div>
                  <p className="promise-quote">
                    “{language === "hu" || !promise.quoteEn ? promise.quoteHu : promise.quoteEn}”
                  </p>
                  <div className="card-bottom">
                    {promise.evidence && (
                      <div className="evidence">
                        <span className="evidence-label">{text.evidence}</span>
                        <p>“{promise.evidence}”</p>
                      </div>
                    )}
                    <div className="source-row">
                      {promise.sourceUrl ? (
                        <>
                          <span>{text.source}{promise.sourceDate ? ` · ${formatDate(promise.sourceDate, language)}` : ""}</span>
                          <a href={promise.sourceUrl} target="_blank" rel="noreferrer">
                            {text.openSource}<span aria-hidden="true"> ↗</span>
                          </a>
                        </>
                      ) : (
                        <span className="no-source">{text.noSource}</span>
                      )}
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="about-section" id="about">
          <div className="about-index">02 / NOTE</div>
          <div className="about-content">
            <p className="section-kicker">{text.aboutLabel}</p>
            <h2>{text.aboutTitle}</h2>
            <p>{text.aboutText}</p>
          </div>
          <div className="about-symbol" aria-hidden="true">↗</div>
        </section>
      </main>

      <footer className="site-footer">
        <a className="footer-brand" href="#top">TISZA PÁRT ÍGÉRETFIGYELŐ</a>
        <p>{text.footer}</p>
        <a href="#top" className="back-top">{text.overview} ↑</a>
      </footer>
    </>
  );
}

export default App;
