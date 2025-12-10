# app.py
import os
import pickle
from pathlib import Path
import streamlit as st
import pandas as pd

from db import create_tables, SessionLocal
from auth import register_user, authenticate_user, login_user_in_session, logout_user
from models import Interaction

# create tables (dev). For production use migrations (alembic).
try:
    create_tables()
except Exception:
    pass

st.set_page_config(page_title="Movie Recommender System", layout="wide")

# session defaults
if 'authenticated' not in st.session_state:
    st.session_state['authenticated'] = False

def show_login_register():
    st.title("Sign in to Movie Recommender")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Login")
        login_user = st.text_input("Username", key="login_user")
        login_pass = st.text_input("Password", type="password", key="login_pass")
        if st.button("Login"):
            user = authenticate_user(login_user, login_pass)
            if user:
                login_user_in_session(user)
                st.rerun()
            else:
                st.error("Invalid username or password")

    with col2:
        st.subheader("Register")
        reg_user = st.text_input("New username", key="reg_user")
        reg_email = st.text_input("Email (optional)", key="reg_email")
        reg_pass = st.text_input("New password", type="password", key="reg_pass", max_chars=72)

        if st.button("Register"):
            reg_email_norm = reg_email.strip() if reg_email else None
            reg_email_norm = reg_email_norm or None
            created = register_user(reg_user, reg_pass, reg_email_norm)

            if created:
                st.success(f"Account {created.username} created — please log in")
            else:
                st.error("Username or email already exists")

    # 🚨 VERY IMPORTANT — stop execution here so no other UI renders
    st.stop()


def load_artifacts():
    """
    Load movies.pkl, similarity.pkl, posters.pkl and normalize posters into a dict:
        posters_dict[movie_id] -> full URL or local path (string) or bytes
    Accepts posters.pkl in multiple shapes:
      - dict mapping movie_id -> full_url or poster_path
      - pandas.DataFrame with columns ['movie_id', 'poster_path'] (poster_path like '/abc.jpg')
      - list/dict-like rows convertible to DataFrame
    """
    base = os.path.dirname(__file__)
    movies_pkl = os.path.join(base, "movies.pkl")
    similarity_pkl = os.path.join(base, "similarity.pkl")
    posters_pkl = os.path.join(base, "posters.pkl")

    missing = [p for p in (movies_pkl, similarity_pkl) if not os.path.exists(p)]
    if missing:
        st.error(f"Missing model files: {missing}. Put them in the project root or update the paths.")
        return None

    try:
        with open(movies_pkl, 'rb') as f:
            movies = pickle.load(f)
        with open(similarity_pkl, 'rb') as f:
            similarity = pickle.load(f)
    except Exception as e:
        st.error(f"Error loading model files: {e}")
        return None

    posters_dict = {}
    if os.path.exists(posters_pkl):
        try:
            with open(posters_pkl, 'rb') as f:
                posters_raw = pickle.load(f)

            # If it's already a dict mapping id -> url/path
            if isinstance(posters_raw, dict):
                for k, v in posters_raw.items():
                    # skip clearly invalid values
                    if v in (None, "", 0):
                        continue
                    # normalize key to int when possible so it matches movies.movie_id types
                    norm_key = k
                    try:
                        if isinstance(k, str) and k.isdigit():
                            norm_key = int(k)
                    except Exception:
                        pass
                    posters_dict[norm_key] = v

            else:
                # try to coerce to DataFrame and interpret columns
                try:
                    df = pd.DataFrame(posters_raw)
                    # common column names
                    id_cols = [c for c in df.columns if c.lower() in ("movie_id", "id", "movieid")]
                    poster_cols = [c for c in df.columns if c.lower() in ("poster_path", "poster", "posterpath")]
                    base_url = "https://image.tmdb.org/t/p/w500"

                    if id_cols and poster_cols:
                        id_col = id_cols[0]
                        poster_col = poster_cols[0]
                        for _, row in df.iterrows():
                            mid = row.get(id_col)
                            p = row.get(poster_col)
                            if p in (None, "", 0):
                                continue
                            # if poster looks like a TMDB poster path (starts with /), prepend base_url
                            pstr = str(p).strip()
                            if pstr.startswith("/"):
                                full = base_url + pstr
                            else:
                                full = pstr
                            try:
                                key = int(mid) if pd.notna(mid) else mid
                            except Exception:
                                key = mid
                            if key is not None:
                                posters_dict[key] = full
                    else:
                        # fallback: try iterating rows as dicts with keys
                        for item in posters_raw:
                            try:
                                if isinstance(item, dict):
                                    mid = item.get("movie_id") or item.get("id")
                                    p = item.get("poster_path") or item.get("poster")
                                    if p in (None, "", 0):
                                        continue
                                    pstr = str(p).strip()
                                    if pstr.startswith("/"):
                                        pstr = "https://image.tmdb.org/t/p/w500" + pstr
                                    if mid is not None:
                                        try:
                                            midk = int(mid)
                                        except Exception:
                                            midk = mid
                                        posters_dict[midk] = pstr
                            except Exception:
                                continue
                except Exception:
                    # unable to interpret posters.pkl - keep posters_dict empty
                    posters_dict = {}
        except Exception:
            posters_dict = {}
    # return normalized posters_dict
    return {"movies": movies, "similarity": similarity, "posters": posters_dict}

def record_interaction(user_id, event_type, detail):
    try:
        db = SessionLocal()
        i = Interaction(user_id=user_id, event_type=event_type, detail=detail)
        db.add(i)
        db.commit()
    except Exception:
        pass
    finally:
        try:
            db.close()
        except Exception:
            pass

# enforce login first
if not st.session_state['authenticated']:
    show_login_register()


# authenticated UI
st.sidebar.write(f"Logged in as {st.session_state.get('username')}")
if st.sidebar.button("Logout"):
    logout_user()
    st.rerun()

artifacts = load_artifacts()
if artifacts is None:
    st.stop()

movies = artifacts['movies']
similarity = artifacts['similarity']
posters = artifacts['posters']  # normalized dict: movie_id -> url/path

st.title('Movie Recommender System')

# adapt to movies structure
try:
    options = movies['title'].values
except Exception:
    if isinstance(movies, pd.DataFrame) and 'title' in movies.columns:
        options = movies['title'].values
    else:
        options = list(movies)

selected_movie_name = st.selectbox("Enter Movie Name", options)

if st.button("Recommend"):
    try:
        # adapt to your similarity structure (numpy array/list expected)
        if hasattr(movies, 'loc') and 'title' in movies.columns:
            movie_index = movies[movies['title'] == selected_movie_name].index[0]
        else:
            movie_index = options.tolist().index(selected_movie_name) if hasattr(options, 'tolist') else options.index(selected_movie_name)

        distances = similarity[movie_index]
        movies_list = sorted(list(enumerate(distances)), reverse=True, key=lambda x: x[1])[1:6]

        # build recommendations using movie_id lookup to posters dict
        recommended_titles = []
        recommended_posters = []
        for pair in movies_list:
            row_idx = pair[0]
            if hasattr(movies, 'iloc'):
                # robust access to movie_id
                try:
                    movie_id = movies.iloc[row_idx].movie_id if 'movie_id' in movies.columns else getattr(movies.iloc[row_idx], 'movie_id', None)
                except Exception:
                    movie_id = None
                title = movies.iloc[row_idx].title
            else:
                movie_id = None
                title = options[row_idx]
            recommended_titles.append(title)

            # try both int and str keys for poster lookup
            poster_url = None
            try:
                if movie_id is not None:
                    poster_url = posters.get(movie_id)
                if not poster_url:
                    poster_url = posters.get(str(movie_id))
            except Exception:
                poster_url = None

            recommended_posters.append(poster_url)

        cols = st.columns(5)
        for idx, col in enumerate(cols):
            with col:
                st.text(recommended_titles[idx])
                p = recommended_posters[idx]
                # ensure p is a usable type (str, bytes, path). Reject numeric 0 etc.
                if p and not (p == 0):
                    try:
                        st.image(p)
                    except Exception:
                        st.image("https://via.placeholder.com/200x300?text=No+Poster")
                else:
                    st.image("https://via.placeholder.com/200x300?text=No+Poster")

        # store interaction (safe to attempt)
        try:
            record_interaction(st.session_state['user_id'], "recommendation", f"movie={selected_movie_name}; recs={recommended_titles}")
        except Exception:
            pass
    except Exception as e:
        st.error("Error generating recommendations: " + str(e))
