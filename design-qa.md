# Poker table visual check

The reference files are `~/Downloads/Poker Example.png` (2559 × 1302) and `~/Downloads/Poker Example 2.png` (2559 × 1322). The second includes 26 pixels of browser chrome. Removing that strip and resizing both images to 1280 × 651 puts the references at approximately half their original pixel density.

The local Chrome captures use one device pixel per CSS pixel. The desktop viewport is 1280 × 651 and the phone viewport is 390 × 844. Screenshots and comparisons are in `%TEMP%/adaptive-table-ui-dec01/`.

| State | Browser capture | Comparison |
| --- | --- | --- |
| Preflop with a blind to call | `turn-desktop.png` | `turn-comparison.jpg`, `turn-controls.jpg` |
| Flop with wager editor open | `wager-desktop.png` | `wager-comparison.jpg`, `wager-controls.jpg` |
| Latest AI action on the felt | `ai-move-desktop.png` | Inspected the move, street and preceding action alongside the cards and dealer button |
| Phone turn and wager editor | `turn-phone.png`, `wager-phone.png` | Inspected portrait controls and checked for horizontal scrolling |

The comparison images place the reference above the live game at the same scale. The chip counts and cards come from actual deals. The project uses 1/2 blinds, two fixed seats, the strategy readout and the on-table AI action indicator. The final controls reflect the requested removal of Options, Leave Seat, Away, Mute and Pause.

## Findings and fixes

- The first desktop capture had a wider action row and a shallower bet editor than the references. The revised desktop grid aligns the action row at the lower right, with larger buttons, a taller slider panel and room for all five presets.
- The coral backs initially blended together. Both cards now have a white edge. The first face-up hole card carries its suit on the exposed edge, so its neighbor can overlap without covering the suit.
- The final flop capture shows the AI move and street between the board and seats. Consecutive actions on different streets remain visible together. The narrow layout places one seat above and one below the board, with the editor reachable at 390 CSS pixels.
- A browser interaction test exposed a stale click listener after using Extra Time. The component now detaches old handlers before binding the next turn. Repeated runs exercised sized raises, cancellation, timed turns, all-ins, the log, the ledger, stop and restart. Browser error checks passed.

final result: passed
