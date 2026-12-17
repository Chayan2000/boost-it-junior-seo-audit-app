# Licence keys and the 7-day trial

## How it works
- First launch starts a 7-day trial. On day 8 the app opens a licence window instead of the main screen.
- Settings > Licence shows the status (trial days left, or who it is licensed to and until when) and takes a key.
- A key is signed with your private key. The app only holds the public key, so it can check keys offline but cannot make them.
- Monthly and yearly keys carry an end date. When it passes, the app asks for a new key.
- Trial and key are stored in `%LOCALAPPDATA%\BoostItJunior\licence.json`, and the first-launch date is also kept in `HKCU\Software\BoostItJunior`.

## One-time setup (on your PC)
```
python tools/make_licence_key.py init
```
This creates your private key at `%USERPROFILE%\.boost_it_licence\private_key.txt` and writes the public key into `boost_it/licensing/public_key.py`. Commit that file and rebuild the app. Until you do, the app accepts no keys (the trial still works).

Back up `private_key.txt` somewhere private (USB stick, password manager). Never commit it, email it or put it in a shared folder. Anyone with it can make keys. If you lose it, run `init --force` and rebuild; keys sold before then stop working in the new build.

## Making a key for a buyer
```
python tools/make_licence_key.py make --name "Ravi Kumar" --email ravi@example.com --plan monthly --days 31
python tools/make_licence_key.py make --name "Ravi Kumar" --plan yearly --days 366
python tools/make_licence_key.py make --name "Ravi Kumar" --plan lifetime
```
Send the printed `BIJ1....` line to the buyer. They paste it in Settings > Licence (or the start-up window) and press Activate.

## Limits
This is a deterrent, not copy protection. Someone determined can edit the app or its files to skip the check, and one key works on any number of PCs (the buyer's name shows in Settings and About, which discourages sharing). Keys cannot be revoked once sent; use short monthly keys if that matters.
