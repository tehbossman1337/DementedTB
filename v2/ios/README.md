# DT Scanner — iPhone companion

A native iOS app that scans product barcodes with the camera and updates your inventory in Demented Toolbox on the Mac mini.
It only talks to your Mac (on your network, or via Tailscale) — nothing goes to the internet.

## What it does
- Scan a barcode → the Mac looks it up. Known barcode → stock goes up and you see the new count. Unknown → name it once
  (pick the Pokémon set + product type from the bundled offline catalog), and it's remembered forever.
- Browse/search your inventory, pull to refresh.
- Pairs to the Mac once with a 6-digit code; the token is kept in the iPhone Keychain.

## Build it on your Mac mini (free, no $99 account)

You need Xcode (free from the App Store) and a free Apple ID.

1. **Open the project.** Double-click `ios/DementedScanner/DementedScanner.xcodeproj`.
   - If Xcode complains about the project file, generate a fresh one instead: install XcodeGen once with
     `brew install xcodegen`, then in `ios/DementedScanner` run `xcodegen generate` and open the project it makes.
2. **Set signing.** Select the **DementedScanner** target → **Signing & Capabilities** → check **Automatically manage signing**
   → Team: **Add an Account…**, sign in with your Apple ID, pick your **Personal Team**. If the bundle id is taken, change it
   to something unique like `com.yourname.dtscanner`.
3. **Plug in your iPhone** with a cable (first time). On the phone, enable **Developer Mode** if prompted
   (Settings → Privacy & Security → Developer Mode) and restart.
4. **Pick your iPhone** as the run destination (top bar) and press **▶ Run**. The app installs and launches.
5. **Trust it.** First launch shows "Untrusted Developer." On the phone: Settings → General → **VPN & Device Management** →
   tap your Apple ID → **Trust**. Launch the app again.

### The 7-day catch (free signing)
A free Apple ID signs apps for **7 days**. After that the app won't open until you plug the phone in and press **▶ Run**
again — same steps, ~20 seconds. (A paid $99/year account makes it last a year, but you don't need it.)

## Turn on phone access in Toolbox (on the Mac)
1. In Demented Toolbox → **Settings → Phone access → On**. It shows your Mac's address (e.g. `mac-mini.local:8765`) and a
   6-digit pairing code.
2. In DT Scanner, type that address and the code, tap **Pair**. Done — scanning works.

## Using it away from home (Tailscale, free)
1. Install **Tailscale** on the Mac mini and the iPhone, sign in to the same account on both.
2. Use the Mac's Tailscale address (its `100.x.y.z` or MagicDNS name) as the address in DT Scanner.
   Now it works from anywhere, with nothing exposed to the public internet.

## Notes
- The offline set catalog (`DementedScanner/Resources/catalog.json`) covers English sets ~2015–present, refreshed from the
  open PokémonTCG dataset. It's the pick-list for naming a new barcode; it doesn't need internet.
- A barcode is just a number — the app can't magically know an unseen one. The first scan of a product you name it; every
  scan after that resolves instantly and offline. Your own catalog builds itself as you scan your stock.
