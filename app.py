"""FRAME — AI-generated Streamlit interface. See README AI Acknowledgement.

All account identity comes from the server-side Streamlit session. Evaluation is
kept in scripts/evaluate.py, outside this consumer-facing application.
"""
import base64
from datetime import datetime
from functools import lru_cache
from html import escape
from zoneinfo import ZoneInfo
import streamlit as st
from cinema.config import ROOT, TOKEN, REGION, TIMEZONE, MODEL_KEY
from cinema import auth, db, recommender, embeddings, posters, spotlight
from cinema.seed import seed
from cinema.tmdb import TMDB, TMDBError, on_this_day, safe_tmdb_url
from cinema.title_search import language_name, search_catalog

# Streamlit runs this script from top to bottom when someone opens the app or uses most
# widgets.
st.set_page_config(page_title='FRAME · Find your next story',page_icon='◈',layout='wide',initial_sidebar_state='auto')
db.init_db()
seed()
# Insert the rules from assets/style.css into the page. Classes such as "hero" and
# "film-card" below refer to that file.
st.markdown('<style>'+(ROOT/'assets/style.css').read_text(encoding='utf-8')+'</style>',unsafe_allow_html=True)
# Session state remembers this visitor's choices between runs. setdefault opens "For
# you" on the first visit and keeps the current page on later clicks.
st.session_state.setdefault('page','For you')
st.session_state.setdefault('refresh',0)
st.session_state.setdefault('user',None)
st.session_state.setdefault('region',REGION if REGION in ['US','CN','GB','HK','JP','CA','AU'] else 'US')
user = st.session_state.user
uid = user['id'] if user else None
# Load the film list for browsing. The second variable lets a detail page look up one
# film directly by its ID.
catalog = db.movies()
by_id = {m['id']:m for m in catalog}
profile = recommender.profile(uid)
client = TMDB()
today = datetime.now(ZoneInfo(TIMEZONE)).date()

# Turn a local image into text that the browser can display inside HTML. The cache
# reuses recently converted images.
@lru_cache(maxsize=256)
def asset_uri(path: str, mime='image/jpeg') -> str:
    return f'data:{mime};base64,'+base64.b64encode((ROOT/path).read_bytes()).decode()

def go(page: str, mid=None):
    # Save the destination before rerunning the script. For a detail page, also
    # remember which film the visitor clicked.
    st.session_state.page = page
    if mid is not None:
        st.session_state.movie_id = mid
    st.rerun()

def poster_markup(m: dict) -> str:
    # A card first tries the poster on disk, then a TMDB image. A film with neither
    # gets a card drawn from its title and year.
    local = posters.FOLDER / f"{m['id']}.jpg"
    if local.exists():
        src = asset_uri(str(local))
    elif m['source']=='tmdb' and m['poster'].startswith('/'):
        src = 'https://image.tmdb.org/t/p/w342'+m['poster']
    else:
        return f'<div class="poster-art"><span class="art-year">{m["year"] or "CINEMA"}</span><strong>{escape(m["title"])}</strong><small>THE FRAME COLLECTION</small></div>'
    return f'<img class="poster" src="{escape(src,quote=True)}" alt="{escape(m["title"],quote=True)} poster" loading="lazy">'

def score_label(m: dict) -> str:
    # Keep the source beside the score: an 8 on TMDB and a 4 on MovieLens use different
    # scales.
    if m.get('vote_average') is not None and m.get('vote_count',0):
        return f'★ {m["vote_average"]:.1f}/10 · TMDB'
    if m.get('ml_count'):
        return f'★ {m["ml_average"]:.1f}/5 · MovieLens'
    return 'Curated selection'

def cards(items: list, prefix: str, columns=5, *, poster_status=None):
    if not items:
        st.info('No films match yet. Try another filter or explore the catalogue.')
        return
    # By default, each slice holds five films. Give each film its own Streamlit column
    # in that row.
    for start in range(0,len(items),columns):
        for col,m in zip(st.columns(columns,gap='medium'),items[start:start+columns]):
            with col:
                # A pending or unavailable slot has no movie details or navigation button.
                if poster_status and m['id'] in poster_status:
                    state = poster_status[m['id']]
                    label = 'Loading poster…' if state == 'loading' else 'Poster unavailable'
                    st.markdown(
                        f'<div class="film-card poster-slot {state}">'
                        f'<div class="poster-placeholder"><span>{label}</span></div>'
                        '<div class="slot-lines" aria-hidden="true"></div></div>',
                        unsafe_allow_html=True,
                    )
                    continue
                suffix = f' · {m["anniversary"]} years ago' if 'anniversary' in m else ''
                # The HTML supplies the poster, title and score. escape() lets
                # punctuation in a title, such as "<", appear as text.
                st.markdown(f'<div class="film-card">{poster_markup(m)}<div class="film-title">{escape(m["title"])}</div>'
                    f'<div class="film-meta">{m["year"] or "Year unavailable"} · {escape(m["genres"].split("|")[0])}{suffix}<br>'
                    f'<span class="score">{score_label(m)}</span></div></div>',unsafe_allow_html=True)
                # Many buttons have the same label. The section name and movie ID give
                # each button a distinct widget key.
                if st.button('Explore film ↗',key=f'{prefix}-{m["id"]}',width="stretch"):
                    go('Film',m['id'])

def home_cards(selected: list, prefix: str):
    # Keep the selected list in ranking order. Each poster changes only its own slot.
    ids = [movie['id'] for movie in selected]
    ready = posters.cached_ids(posters.FOLDER, ids)
    waiting = posters.queue_missing(selected, ready, client)

    @st.fragment(run_every=1 if waiting else None, key=f'{prefix}_posters')
    def draw():
        available = posters.cached_ids(posters.FOLDER, ids) if waiting else ready
        pending = posters.queue_missing(selected, available, client) if waiting else set()
        if waiting and not pending:
            st.rerun()  # All downloads settled. Rebuild with the timer disabled.
        status = {
            mid: 'loading' if mid in pending else 'unavailable'
            for mid in ids if mid not in available
        }
        cards(selected, prefix, poster_status=status)

    draw()


# Light DOM lets the welcome slide inherit the same .hero styles as the original banner.
render_reel = st.components.v2.component(
    'frame_spotlight',
    html=('<section class="frame-reel" aria-label="Featured films" aria-roledescription="carousel">'
          '<div class="reel-stage"></div><div class="reel-controls" hidden>'
          '<button type="button" data-action="prev" aria-label="Previous slide">‹</button>'
          '<output aria-live="off"></output>'
          '<button type="button" data-action="next" aria-label="Next slide">›</button>'
          '<button type="button" data-action="playback" aria-label="Pause slideshow">Ⅱ</button>'
          '</div></section>'),
    js=(ROOT / 'assets/spotlight.js').read_text(encoding='utf-8'),
    isolate_styles=False,
)


def home_banner():
    hero = asset_uri('assets/hero.svg','image/svg+xml')
    welcome = (f'<div class="hero" style="background-image:url({hero})"><div class="eyebrow">For the endlessly curious</div>'
        '<h1>A little less scrolling.<br>A lot more <em>cinema.</em></h1>'
        '<p>Discover stories that stay with you.<br>A personal selection, shaped by what you love.</p>'
        '<span class="hero-credit">YOUR NEXT CHAPTER AWAITS &nbsp; ◈</span></div>')
    films, waiting = spotlight.lineup(client, today)

    @st.fragment(run_every=2 if waiting else None, key='home_spotlight')
    def draw():
        current = films
        if waiting:
            current, pending = spotlight.lineup(client, today)
            if not pending:
                st.rerun()  # Rebuild once with polling disabled.
        if not current:
            st.markdown(welcome, unsafe_allow_html=True)
            return
        slides = [welcome]
        for film in current:
            poster = asset_uri(str(posters.FOLDER / f"{film['id']}.jpg"))
            title = escape(film['title'])
            released = datetime.fromisoformat(film['release_date']).strftime('%d %B %Y')
            slides.append(
                f'<article class="reel-film" hidden style="--art:url({poster})">'
                f'<div class="reel-caption"><div class="eyebrow">Popular new releases · TMDB</div>'
                f'<h2>{title}</h2><p>Released {released}</p></div>'
                f'<img src="{poster}" alt="Poster for {title}"></article>'
            )
        render_reel(data={'slides': ''.join(slides)}, key='home_featured_films')

    draw()


# Five familiar titles across different genres. Registration is the only entry point.
TASTE_FILMS = (27205, 862, 129, 238, 313369)


def close_taste():
    st.session_state.pop('taste_step', None)


@st.dialog('Tune your taste', on_dismiss=close_taste)
def taste_questionnaire():
    questions = [by_id[mid] for mid in TASTE_FILMS if mid in by_id]
    step = st.session_state.taste_step
    if step >= len(questions):
        close_taste()
        st.rerun()

    movie = questions[step]
    st.caption(f'Film {step + 1} of {len(questions)}')
    st.progress((step + 1) / len(questions))
    st.subheader(movie['title'])
    st.caption(f"{movie['year']} · {movie['genres'].replace('|', ' / ')}")
    st.write(movie['overview'])
    st.write('How would you rate this film?')
    st.caption('Choose a score to save it and continue. 1 = disliked it · 5 = loved it.')

    def advance():
        if step + 1 == len(questions):
            close_taste()
        else:
            st.session_state.taste_step = step + 1
        st.rerun()

    # Answer inside the dialog. Only an explicit star rating updates the model.
    for stars, col in enumerate(st.columns(5), start=1):
        if col.button(f'{stars} ★', key=f'taste_{step}_{stars}', width='stretch'):
            recommender.rate(uid, movie['id'], stars)
            advance()

    if st.button("Haven’t seen it", key=f'taste_pass_{step}'):
        advance()
    if st.button('Skip questionnaire', key='taste_exit'):
        close_taste()
        st.rerun()


# Both the sign-in button and the dismiss action update this flag; the last lines of
# the script use it to show the dialog.
def close_account():
    st.session_state.account_open = False

def open_account():
    st.session_state.account_open = True

@st.dialog('Your seat at FRAME',on_dismiss=close_account)
def account():
    # The two tabs share a dialog. Each form sends its fields together when the visitor
    # presses its submit button.
    tab_login, tab_register = st.tabs(['Sign in','Create account'])
    with tab_login:
        with st.form('login'):
            name = st.text_input('Username',key='login_name',max_chars=30)
            pwd = st.text_input('Password',type='password',key='login_pwd',max_chars=128)
            submitted = st.form_submit_button('Sign in',width="stretch",type='primary')
        if submitted:
            try:
                result = auth.login(name,pwd)
                if result:
                    # Keep the signed-in account in this session so later pages can use
                    # its ID to load ratings and lists.
                    st.session_state.user = result
                    st.session_state.page = 'For you'
                    st.session_state.refresh = 0
                    close_account()
                    st.rerun()
                st.error('Username or password is incorrect.')
            except ValueError as exc:
                st.error(str(exc))
    with tab_register:
        st.caption('Your ratings and lists belong to your local account. Passwords are stored as salted hashes.')
        with st.form('register'):
            name = st.text_input('Choose a username',max_chars=30)
            pwd = st.text_input('Choose a password',type='password',max_chars=128)
            confirmation = st.text_input('Confirm password',type='password',max_chars=128)
            submitted = st.form_submit_button('Create my account',width="stretch",type='primary')
        if submitted:
            if pwd != confirmation:
                st.error('The passwords do not match.')
            else:
                try:
                    new_id = auth.register(name,pwd)
                    # After closing the registration dialog, open the one-time survey on Home.
                    st.session_state.user = {'id':new_id,'username':name.strip()}
                    st.session_state.page = 'For you'
                    st.session_state.taste_step = 0
                    st.session_state.refresh = 0
                    close_account()
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

# Widgets indented under "with st.sidebar" appear in the sidebar on every page.
with st.sidebar:
    st.markdown('<div class="brand"><span>◈</span> FRAME</div><div class="brand-sub">A WORLD OF STORIES</div>',unsafe_allow_html=True)
    st.caption('DISCOVER')
    # Each pair supplies a button label and icon. The current page gets the primary
    # button style.
    for label, icon in [('For you','✦'),('Explore','⌕'),('My collection','▤')]:
        if st.button(f'{icon}   {label}',type='primary' if st.session_state.page==label else 'secondary',width="stretch"):
            go(label)
    st.markdown('<div class="divider"></div>',unsafe_allow_html=True)
    st.caption('YOUR SPACE')
    if user:
        st.write(f'**{user["username"]}**')
        st.caption(f'{len(profile["ratings"])} rated · {len(profile["watchlist"])} on your watchlist')
        if st.button('Sign out',width="stretch"):
            for key in list(st.session_state):
                del st.session_state[key]
            st.rerun()
    else:
        st.markdown('<p class="account-note">Great films are personal.<br>Make this space yours.</p>',unsafe_allow_html=True)
        if st.button('Sign in / Join FRAME',width="stretch"):
            open_account()
    # This country selection controls the viewing providers on the film page. The
    # calendar uses the time zone from config.py.
    st.selectbox('Watching from',options=['US','CN','GB','HK','JP','CA','AU'],key='region',
                 format_func=lambda x:{'US':'United States','CN':'Mainland China','GB':'United Kingdom','HK':'Hong Kong','JP':'Japan','CA':'Canada','AU':'Australia'}[x])
    if st.button('About & connections',width="stretch"):
        go('About')
    st.markdown('<div class="account-note">Made for the love of cinema.<br><small>P4ML · Qingyi & Yuxiang</small></div>',unsafe_allow_html=True)

# The if/elif branches below draw one main page according to the name saved by go().
# Older open sessions may still refer to the retired onboarding page.
if st.session_state.page == 'Tune your taste':
    st.session_state.page = 'For you'
page = st.session_state.page
st.markdown(f'<div class="topline"><span>THE PERSONAL CINEMA JOURNAL &nbsp; / &nbsp; <b>{escape(page.upper())}</b></span>'
            f'<span>{today.strftime("%d %B %Y").upper()}</span></div>',unsafe_allow_html=True)

if page == 'For you':
    home_banner()
    if uid and 'taste_step' in st.session_state:
        taste_questionnaire()
        st.stop()

    # The two numbers split this row in a 3:1 ratio, giving the welcome text more room
    # than the button.
    left,right = st.columns([3,1])
    with left:
        st.caption('Welcome back, '+user['username']+'. Your next story is waiting.' if user else 'Start exploring. Rate a few films when you’re ready to make it personal.')
    with right:
        if st.button('Find my next film →',type='primary',width="stretch"):
            go('Explore')
    st.markdown(f'<div class="day-card"><div class="calendar"><small>{today.strftime("%b").upper()}</small><strong>{today.day:02}</strong></div>'
        '<div><div class="eyebrow">On this day</div><h3>Some stories never get old.</h3>'
        '<p>Rediscover acclaimed films first released on this date in years gone by.</p></div></div>',unsafe_allow_html=True)
    # Check saved films first. The button below lets the visitor request more
    # anniversary candidates from TMDB.
    anniversary = on_this_day(catalog,today,profile['hidden'])
    if anniversary:
        st.caption('Same month, same day · TMDB primary release date · score ≥ 7/10 · at least 200 votes')
        home_cards(anniversary[:5], 'anniversary')
    elif TOKEN:
        st.caption('No qualifying films in your saved catalogue for today. Search film history below.')
    else:
        st.caption('Film history will arrive when TMDB is connected. Exact release dates and scores are required; sample data is not substituted.')
    if TOKEN and st.button('Search this date in film history',key='today_sync'):
        try:
            with st.spinner('Looking through releases from 1950 onwards… This first search may take a few minutes.'):
                report = client.anniversary(today)
            st.session_state['today_report'] = (today.isoformat(),report)
            st.rerun()
        except TMDBError as exc:
            st.warning(str(exc)+' Results from completed years remain saved; retry to continue.')
    report = st.session_state.get('today_report')
    if report and report[0] == today.isoformat():
        st.caption('Searched 1950–'+str(today.year-1)+('. Some years have more results than the three-page limit.' if report[1]['truncated'] else '.'))
    st.markdown('<div class="divider"></div>',unsafe_allow_html=True)
    a,b = st.columns([4,1])
    with a:
        st.subheader('Picked for your next evening')
        st.markdown('<div class="section-note">Inspired by your ratings. A few discoveries along the way.</div>' if profile['ratings'] else
                    '<div class="section-note">A well-loved starting point. Your ratings will make it yours.</div>',unsafe_allow_html=True)
    with b:
        # Each click advances a counter. recommend() uses it to choose a different
        # batch from the ranked catalogue.
        if st.button('↻  New selection',width="stretch"):
            st.session_state.refresh += 1
            st.rerun()
    st.caption(f'{len(catalog):,} films to discover · Use Explore to search the full collection.')
    ranked = recommender.recommend(catalog, uid, 20, st.session_state.refresh)
    home_cards(ranked, 'home')

elif page == 'Explore':
    st.subheader('Follow your curiosity.')
    st.markdown('<div class="section-note">A familiar favorite. An unexpected discovery. There’s a story for every mood.</div>',unsafe_allow_html=True)
    # The search box returns the title typed by the viewer. strip() removes spaces at
    # either end.
    query = st.text_input('Search films',key='film_query',placeholder='Enter a film title…').strip()
    with st.expander('Refine your search',expanded=True):
        # Four columns place the genre, language, year and score controls side by side.
        c1,c2,c3,c4 = st.columns(4)
        genre = c1.selectbox('Genre',['All genres']+sorted({g for m in catalog for g in m['genres'].split('|') if g}))
        language = c2.selectbox('Original language',['All languages']+sorted(
            {m['language'] for m in catalog if m['language']},key=language_name),
            format_func=lambda code: 'All languages' if code=='All languages' else language_name(code))
        years = c3.slider('Release years',1900,max(today.year,2026),(1900,max(today.year,2026)))
        minimum = c4.slider('Minimum TMDB score',0.0,10.0,0.0,.5,help='A nonzero threshold excludes films without a fetched TMDB score.')
        with_synopsis = st.checkbox('Only films with story summaries',value=False,key='with_synopsis')
    # This button runs a separate online search. Saved results join the local catalogue
    # on the next run.
    if TOKEN and query and st.button('Search TMDB for more films'):
        try:
            with st.spinner('Searching TMDB…'):
                added = client.search(query)
            if added:
                st.rerun()
            else:
                st.info('No matching catalogue titles found on TMDB.')
        except TMDBError as exc:
            st.warning(str(exc))
    # Follow search_catalog() in cinema/title_search.py to see how typing part of a
    # title finds local matches.
    matches = search_catalog(catalog,query)
    # A title match must also pass every selected filter. An unknown year is allowed
    # when the full year range is selected.
    found = [m for m in matches if (genre=='All genres' or genre in m['genres'].split('|'))
             and (language=='All languages' or m['language']==language)
             and ((m['year'] is not None and years[0]<=m['year']<=years[1])
                  or (m['year'] is None and years==(1900,max(today.year,2026))))
             and (minimum==0 or (m['vote_average'] or 0)>=minimum)
             and (not with_synopsis or m['overview']) and m['id'] not in profile['hidden']]
    st.caption(f'{len(found):,} films · TMDB search expands your local catalogue when connected.')
    st.caption('Some catalogue entries have title, year and rating only. Story summaries and posters can be added through TMDB.')
    # Show up to 20 cards per page. For page 2, the slice starts at index 20 and stops
    # just before index 40.
    pages = max(1,(len(found)+19)//20)
    index = st.number_input('Page',min_value=1,max_value=pages,value=1,step=1)
    cards(found[(index-1)*20:index*20],'search')

elif page == 'Film':
    # Recover the film ID set by the card button. Stop here if that ID is missing from
    # the current catalogue.
    m = by_id.get(st.session_state.get('movie_id'))
    if not m:
        st.info('This film is not in the local catalogue.')
        st.stop()
    if st.button('← Back to your selection'):
        go('For you')
    # The narrow column holds the poster. The wider column holds the synopsis, score
    # and account actions.
    image_col,info_col = st.columns([1,2.8],gap='large')
    with image_col:
        st.markdown('<div class="detail-poster">'+poster_markup(m)+'</div>',unsafe_allow_html=True)
    with info_col:
        st.markdown('<div class="eyebrow">The FRAME collection</div>',unsafe_allow_html=True)
        st.markdown(f'<div class="detail-title">{escape(m["title"])}</div>',unsafe_allow_html=True)
        st.caption(f'{m["year"] or "Year unavailable"}  ·  {m["genres"].replace("|"," / ")}  ·  {score_label(m)}')
        st.write(m['overview'] or 'A synopsis is not available in the local catalogue. Connect TMDB to load movie details.')
        if m['source']=='sample':
            st.caption('Original sample synopsis. MovieLens scores, when shown, are from the downloaded dataset.')
        if m['release_date']:
            st.caption('Primary release date: '+m['release_date'])
        if uid:
            # Moving the slider selects a value. Pressing Save rating calls rate() in
            # cinema/recommender.py and updates the model.
            with st.form(f'rate-{m["id"]}'):
                rating = st.select_slider('Your rating',options=[1.0,1.5,2.0,2.5,3.0,3.5,4.0,4.5,5.0],value=float(profile['ratings'].get(m['id'],3.5)))
                save = st.form_submit_button('Save rating',type='primary')
            if save:
                changed = recommender.rate(uid,m['id'],rating)
                st.session_state.flash = 'Rating saved. Your recommendations have been updated.' if changed else 'Your rating is already saved.'
                st.rerun()
            if m['id'] in profile['ratings'] and st.button('Remove my rating'):
                recommender.rate(uid,m['id'],None)
                st.rerun()
            # Each button toggles one shelf independently. A saved film can later be
            # marked as watched without changing its rating.
            cols = st.columns(3)
            for col,kind,label in zip(cols,['watchlist','watched','hidden'],['Want to watch','Watched','Not interested']):
                active = m['id'] in profile[kind]
                if col.button(('✓ ' if active else '+ ')+label,key='toggle-'+kind,width="stretch"):
                    recommender.set_list(uid,m['id'],kind,not active)
                    st.rerun()
        else:
            if st.button('Sign in to rate & save',type='primary'):
                open_account()
        # pop() displays the message once, so it disappears on later interactions.
        if st.session_state.get('flash'):
            st.success(st.session_state.pop('flash'))
        if TOKEN and st.button('Update movie details'):
            try:
                client.detail(m['id'])
                st.rerun()
            except TMDBError as exc:
                st.warning(str(exc))
    st.markdown('<div class="divider"></div>',unsafe_allow_html=True)
    st.subheader('Make it movie night')
    st.caption('Legal viewing options · '+st.session_state.region+' · Availability data by JustWatch via TMDB')
    if TOKEN:
        # Choose the provider list for the viewer's region from TMDB's response.
        try:
            providers = client.get(f'movie/{m["id"]}/watch/providers',ttl=12*3600).get('results',{}).get(st.session_state.region,{})
            groups = [(key,label) for key,label in [('flatrate','Subscription'),('rent','Rent'),('buy','Buy'),('free','Free'),('ads','With ads')] if providers.get(key)]
            for key,label in groups:
                st.write('**'+label+'** · '+', '.join(p['provider_name'] for p in providers[key]))
            if not groups:
                st.info('No provider information is available for this region. This does not mean no legal option exists.')
            link = providers.get('link','')
            if link and safe_tmdb_url(link):
                st.link_button('See viewing options on TMDB ↗',link)
        except TMDBError as exc:
            st.info(str(exc))
    else:
        st.info('Connect TMDB to see current subscription, rental and purchase options in your region.')
    st.caption('FRAME recommends films and links to legal providers. It does not play or host movies.')
    with st.expander('Community reviews'):
        if TOKEN:
            # Fetch reviews when requested and show a short excerpt from each of the
            # first three returned.
            if st.button('Load reviews from TMDB'):
                try:
                    reviews = client.get(f'movie/{m["id"]}/reviews').get('results',[])[:3]
                    if not reviews:
                        st.caption('No reviews available.')
                    for review in reviews:
                        st.write('**'+str(review.get('author','TMDB member'))+'**')
                        # Short excerpts only. Plain text prevents untrusted markup/links.
                        excerpt = ' '.join(review.get('content','').split()[:24])
                        st.text(excerpt+'…')
                        if safe_tmdb_url(review.get('url','')):
                            st.link_button('Read the full review',review['url'])
                except TMDBError as exc:
                    st.warning(str(exc))
        else:
            st.caption('Reviews become available when TMDB is connected.')
    st.markdown('<div class="divider"></div>',unsafe_allow_html=True)
    st.subheader('More like this')
    st.markdown('<div class="section-note">Similar stories, themes and worlds. Find another film that speaks to you.</div>',unsafe_allow_html=True)
    # Use this film's saved text vector to find up to five similar stories. This lookup
    # also excludes the viewer's hidden films.
    related = embeddings.similar(m['id'],catalog,5,profile['hidden'])
    if related:
        cards(related,'similar')
    elif not m['overview']:
        st.info('This film needs a story summary before we can find similar stories.')
    else:
        st.info('Story matching is not prepared for this film yet.')
    # Rebuild missing or outdated text vectors when the viewer asks for fresh story
    # matches.
    if st.button('Update story matches',help='Prepares the pretrained text model and caches new or changed summaries.'):
        try:
            with st.spinner('Preparing story matches… The first model download may take a few minutes.'):
                embeddings.prepare(catalog)
            st.rerun()
        except Exception:
            st.warning('The text model could not be prepared. Check your connection and run the setup command in README. No substitute similarity scores are shown.')

elif page == 'My collection':
    st.subheader('A collection that’s yours.')
    if not uid:
        st.info('Sign in to keep your watchlist, ratings and viewing history in one place.')
    else:
        categories = {'Watchlist': 'watchlist', 'Rated': 'ratings', 'Watched': 'watched', 'Hidden': 'hidden'}
        tabs = st.tabs(list(categories), key='collection_category', on_change='rerun')
        # Render only the active category, even when a film belongs to several lists.
        for tab, field in zip(tabs, categories.values()):
            if tab.open:
                with tab:
                    items = [movie for movie in catalog if movie['id'] in profile[field]]
                    if items:
                        cards(items, 'collection')
                    else:
                        st.info('No films here yet.')

elif page == 'About':
    st.subheader('Good stories. A more personal way to find them.')
    st.write('FRAME is a local movie discovery project by Qingyi and Yuxiang for Programming for Machine Learning. '
             'Rate films to shape your recommendations, discover similar stories, revisit cinema history, and find legal viewing options.')
    st.write('**Your data stays in this project’s SQLite database.** Each account has separate ratings and lists. Movie factors learn from ratings across local accounts.')
    st.write('**Connections**')
    if TOKEN:
        st.success('TMDB token configured. Movie details and viewing options can be requested.')
    else:
        st.info('Local collection mode · TMDB has not been connected yet.')
        st.caption('To connect, set TMDB_READ_ACCESS_TOKEN in the project’s .env file and restart FRAME.')
    # Read the saved model state and cache count to show which recommendation data is
    # available on this machine.
    with db.connect() as con:
        baseline = db.get_state(con,'baseline',{})
        count = con.execute('SELECT COUNT(*) FROM embeddings WHERE model=?',(MODEL_KEY,)).fetchone()[0]
    st.write(f'{len(catalog):,} films in your local catalogue · {count:,} cached story embeddings')
    st.caption('MovieLens baseline ready.' if baseline.get('trained') else 'Initial ratings model not prepared. Run the bootstrap command in README.')
    st.write('**Data & credits**')
    st.write('MovieLens ratings: GroupLens Research. Demo synopses: original summaries. Promotional posters: respective rights holders via TMDB. '
             'Viewing availability: JustWatch via TMDB. History matches use TMDB primary release dates, with a score of at least 7 and at least 200 votes.')
    st.caption('This product uses the TMDB API but is not endorsed or certified by TMDB. The interface and implementation were created with AI assistance; see README for authorship and review status.')
    st.link_button('Visit TMDB','https://www.themoviedb.org/')
    st.link_button('MovieLens dataset & terms','https://grouplens.org/datasets/movielens/latest/')

# Every main page ends with these credits. The sign-in dialog can open over any of
# them.
st.markdown('<div class="footer">◈ &nbsp; FRAME &nbsp; / &nbsp; FIND YOUR NEXT STORY<br>Movie data & imagery: TMDB and respective rights holders · Ratings: MovieLens / GroupLens · Viewing availability: JustWatch<br>This product uses the TMDB API but is not endorsed or certified by TMDB.</div>',unsafe_allow_html=True)

if st.session_state.get('account_open'):
    account()
