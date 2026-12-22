# Competitor Insights

A Plotly Dash dashboard that sets one resort against its competitors, using public guest reviews.
Any hotel in the workbook can be the resort; all others become competitors.

**The data is not in this repository.** It holds guests' reviews, so `.gitignore` keeps the `Data/` folder and every
Excel, CSV and pickle file out of git. You need the workbook to run the dashboard: see step 2.

## Set up

1. Get the code and install the packages (Windows PowerShell, in the project folder):

   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Create a folder named `Data` next to `app.py` and put the workbook in it. Its name must contain `Competitors`,
   for example `La Cabana Competitors.xlsx`. The sheets it needs are listed [below](#the-workbook).

3. Create your login. It is saved in `.env`, which stays out of git:

   ```powershell
   python set_password.py
   ```

4. Build the data file, check it and start the dashboard:

   ```powershell
   python build_pickle.py        # Excel -> Data\competitor_data.pkl
   python -m pytest              # checks the data file, the numbers and the pages
   python app.py                 # open http://127.0.0.1:8060
   ```

Repeat step 4 after changing the workbook, or the limits in `competitors/config.py`.

To put it online, follow [docs/deploy-render.md](docs/deploy-render.md).

## Pages

| Page | What it answers |
|---|---|
| Overview | Rating, complaints, owner replies and price against competitors; price and rating map |
| Pain points vs competitors | Which themes and issues guests complain about more or less than at competitors, what to fix first, quotes |
| Experience drivers | What guests talk about and praise, and how far each theme moves the rating |
| Hotels & categories | Every hotel with its price and rating category |

The filters at the top apply to every page: your resort, price category, rating category, competitors, review sites.

## The workbook

| Sheet | One row per | Columns the dashboard reads |
|---|---|---|
| `Hotels` | hotel | `hotel_id`, `hotel`, `layer`, `avg_room_price_per_night_inr`, `n_price_samples` |
| `Reviews 2026` | review | `review_id`, `hotel_id`, `hotel`, `source`, `rating_native`, `rating_scale`, `rating_5`, `title`, `text`, `review_date`, `traveller_type`, `owner_response`, `sub_ratings` |

## Project files

```
app.py                     the dashboard: pages and filters
set_password.py            creates logins in .env
wsgi.py, render.yaml       server start and Render setup
build_pickle.py            workbook -> Data/competitor_data.pkl
competitors/config.py      file locations, price and rating limits
competitors/data.py        reads the workbook, puts hotels into categories
competitors/nlp.py         themes, issues and tone of the review text
competitors/analytics.py   shares, and the resort against its competitors
competitors/schema.py      what the data file must contain; saving and loading
competitors/charts.py      charts
competitors/auth.py        sign-in page and session guard
competitors/upload.py      data upload page for admins
tests/                     data file, analytical, page, login and server tests
docs/data-file.md          columns of the data file and the category rules
```

## Good to know

* **Sign-in.** Every page needs a login. Where the server has a disk, the users in `DASHBOARD_ADMINS` can upload data at `/admin/data`.
* **Like for like.** Guests are more critical on Booking.com than on TripAdvisor, and hotels have different mixes of
  the two. Competitors are therefore measured on the resort's own mix of sites. Sites where one side has fewer than 5
  reviews are left out of the comparison, but "Fix first" does count them.
  So the resort's *compared* numbers change with the competitors you choose. The big numbers, the "all reviews" bars and
  the dark upright bars count all the resort's reviews and stay the same. Light teal and gold are the fair comparison.
* **Text analysis** is rule based and reads English and Hinglish. Reviews in other languages count in the ratings only.
* **Before pushing**, `git status --ignored` should list `Data/` under "Ignored files".
