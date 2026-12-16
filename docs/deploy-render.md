# Put Wexlo online with Render

This gives pilot shops a web address they open on their phones (and add to the home
screen). One Render web service runs the Dockerfile (API + Wexlo Business + the personal
app) and one Render Postgres holds the data. Both are in Frankfurt, Render's closest
region to Kenya.

Cost (Render pricing page, Dec 2026): web service 0.5c-512mb **$7/month** + Postgres
0.1c-256mb **$6/month** = about **$13/month**. Render bills the card on your account.

## One-time setup (about 15 minutes)

1. Go to https://dashboard.render.com and sign up (GitHub sign-in is easiest). Add a card
   under Billing.
2. Click **New > Blueprint**. Connect GitHub if asked, and give Render access to the
   `omarMuhamud/Wexlo` repository.
3. Pick the `Wexlo` repo. Render reads `render.yaml` and shows two things to create:
   `wexlo` (web service) and `wexlo-db` (Postgres). For `BUSINESS_HOSTS` and
   `PERSONAL_HOSTS` leave the boxes empty for now.
4. Click **Apply**. The first build takes about 5–10 minutes. When the service shows
   **Live**, open its address, e.g. `https://wexlo.onrender.com` (Render may add a few
   letters if that name is taken).
5. You should see the Wexlo Business sign-in. Create your owner account, then your
   business. Migrations run by themselves at startup.

Render generates `SECRET_KEY` and connects `DATABASE_URL`; nothing secret is typed or
committed. The app refuses to start in production without a long secret key, HTTPS
cookies and Postgres, so a misconfigured deploy fails loudly instead of running unsafely.

## Every update

Each push to `main` redeploys automatically (CI runs the tests on GitHub too). New
database migrations apply on startup.

## Pilot shops

- Send the owner the address. On Android Chrome: menu > **Add to Home screen**; on iPhone
  Safari: Share > **Add to Home Screen**. It then opens like an app, and Sell keeps working
  when the network drops (sales are sent when it's back).
- Staff sign in with **I'm staff** using the phone number and PIN the owner set on the
  Staff page.

## Later: your own domain

When you buy a domain (e.g. wexlo.co.ke), in Render > wexlo > Settings > Custom Domains add
`business.<domain>` (and `app.<domain>` for the personal app), add the DNS records Render
shows, then set the environment variables:

- `BUSINESS_HOSTS=business.<domain>`
- `PERSONAL_HOSTS=app.<domain>`

Any other address keeps getting Wexlo Business (`DEFAULT_APP=business`).

## Good to know

- **The Ask tab** runs without the local AI model on Render (`WEXLO_AI=off`): it uses the
  rule-based answers, and every number is still computed from the books.
- **Backups:** before inviting shops, check the backup options on the `wexlo-db` page in
  Render and take an export now and then (Render > wexlo-db > Recovery/Backups).
- **Plaid** stays sandbox-only and is not configured on Render; it isn't needed in Kenya.
- **One instance:** the login lockout counter lives in memory, so keep the service at one
  instance until it moves to the database.
