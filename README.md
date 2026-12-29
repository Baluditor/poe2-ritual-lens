# Ritual Lens

Ritual Lens reads the Favours grid in Path of Exile 2 and labels recognized items with an estimated Chaos Orb price. It runs on 64-bit Windows.

**[Download the Windows installer](https://github.com/Baluditor/poe2-ritual-lens/releases/latest/download/Ritual-Lens-Setup.exe)** for automatic updates. The [portable app](https://github.com/Baluditor/poe2-ritual-lens/releases/latest/download/Ritual-Lens.exe) runs without installation and needs manual updates.

Both downloads are unsigned. The [latest release](https://github.com/Baluditor/poe2-ritual-lens/releases/latest) includes SHA-256 checksums for both files.

![Ritual Lens showing the Omen catalog and scan settings](docs/window.png)

## First scan

1. Run `Ritual-Lens-Setup.exe` to install the app or open `Ritual-Lens.exe` for a portable session.
2. Select your league and click **Refresh prices**. The first release includes a Conquerors of Wraeclast snapshot for offline use.
3. Leave the app open or minimized. In PoE 2, open **Favours** and press **F4** once. A green **ON** badge appears at the top center of the screen. You can change **Overlay key** in the sidebar.
4. Gold marks items at or above the threshold, initially 5c. Pink outlines mark slots that need a manual check. If a tooltip covers rewards, move the pointer away and scan again.
5. Prices are per item. The badges round prices to fit. The ranked list shows more precision. Check stack counts and unique rolls in game.
6. Press **F4** again to stop. Clicks and Esc leave the overlay open. **Last scan** groups repeated rewards by name.

## Choose when to scan

**Automatic** checks the board every 0.25 seconds by default. In **Scan every**, enter the interval in seconds and press Enter. For example, enter `0.5` for two checks per second. A slow scan can delay the next one. When the panel closes or a tooltip obscures the rewards, the overlay can show the last clear scan.

**Manual** scans once when you turn the overlay on. Press **F5** after each reroll to replace the displayed prices. Until you rescan, the prices belong to the previous board. You can change **Rescan key** independently of **Overlay key**. The app remembers both keys, the mode and the automatic interval.

**Start on return** gives you 15 seconds to switch back to PoE 2 and start the selected mode. **Stop live prices** ends it. If you switch away from the game, the overlay stays visible. Returning to the game resumes automatic scanning. Manual mode waits for your rescan key.

**Open screenshot** reads a saved frame once. Windows may omit the overlay from screenshots and recordings because Ritual Lens asks Windows to keep its own price tags out of the scan. Windowed fullscreen works best.

## Choose what to highlight

Set the amounts in **Chaos per item**. Press Enter or click outside a field to save. The scanner compares the full price before rounding it for display.

| Setting | Default | Effect |
| --- | --- | --- |
| Hide below | 0c | Removes cheaper items from the grid overlay, ranked list and **Last scan**. The catalog still lists them. |
| Mint border from | 0c | Adds a mint outline at this price. Cheaper visible items get a price label only. |
| Gold border from | 5c | Adds a gold outline and gold price label. Gold takes priority over mint. |

For example, set **Hide below** to 1c, **Mint border from** to 3c and **Gold border from** to 5c. An item worth 0.5c disappears, 2c gets a price label, 3c gets a mint border and 5c gets gold.

**Show unpriced items** keeps unknown prices and pink warnings visible even when you set a minimum. Turning this off can hide valuable items the scanner cannot identify. If your filters hide every reward, the **ON** badge stays visible and explains why no prices appear. Press **F4** again to stop scanning and remove the badge.

## What the prices mean

The app converts [poe.ninja exchange and stash estimates](https://poe.ninja/docs/api) to Chaos with the rates in the same response. It excludes Runeforged and Runemastered bases. An ordinary unique can sell for a very different price depending on its rolls, sockets and other properties.

The catalog includes 45 [Omen names](https://poe2db.tw/us/Omen), 516 [unique names](https://poe2db.tw/us/Unique_item) with separate prices for the three Grand Spectrum variants, 36 [Idols](https://poe2db.tw/Economy_Idols), 53 currencies and three Ritual fragments. It includes items beyond the current Ritual reward pool.

- **No quote** or **?** means the selected league has no estimate for that entry.
- The scanner checks fine details when two Omens look alike. If the result is still ambiguous it marks the slot pink. A pink slot can also mean the pointer or a tooltip is in the way. Check unmarked rewards too, since the scanner can still miss a slot.
- The historical Omen of Recombination shares artwork with Omen of Bartering. The scanner uses the latter name. Some currency tiers also look identical. Check their tiers in game.
- Use the **All** tab and search by name or base for a manual price check. Refreshing replaces the league's saved prices only after the new data passes validation.

## Data and privacy

Ritual Lens reads the foreground PoE 2 window on demand or at your chosen interval. It compares rewards with the local catalog and uses saved prices. **Refresh prices** fetches new market quotes. Images stay on your PC. The app does not read game memory, send input to the game, use the clipboard or place trades. It contacts poe.ninja for leagues and prices. The installed edition checks the configured GitHub release feed for app and catalog updates. The portable edition uses manual app upgrades.

Prices and preferences live under `%LOCALAPPDATA%\Ritual Lens`. You can close the app and remove this folder to reset them.

See the [build and release guide](packaging/BUILD.md) and [third-party notices](packaging/Third-party%20notices.txt). This independent tool is unaffiliated with Grinding Gear Games.
