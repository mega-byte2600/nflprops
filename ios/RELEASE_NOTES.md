# Prop Desk 0.1.0 — Internal TestFlight MVP

Prop Desk is an iPhone decision-support app for NFL player props. This build
tests whether calibrated, clearly labelled probability distributions help users
research a weekly slate more effectively.

## Included

- This Week groups props by game and keeps data freshness visible.
- Search finds players across the available slate.
- Prop detail gives an answer in natural frequencies, an 80% interval, and a
  20-dot predictive distribution.
- Only markets that pass the documented calibration gate receive a probability.
  Other markets are visibly experimental.
- Method explains the model, limitations, nflverse attribution, and responsible
  gambling resources.
- Signed snapshots use Ed25519 verification. Release builds reject unsigned,
  tampered, unknown-key, and incompatible-schema data.
- The app works offline from its last verified bundled or cached snapshot.

## Known limitations

- MVP lines are illustrative historical medians, clearly labelled in the app.
  They are not live sportsbook prices and no market edge is claimed.
- Injuries, depth-chart changes, weather, and current sportsbook prices are not
  yet incorporated into the released snapshot.
- The first internal TestFlight round is a usability and comprehension test.
  It is not evidence of profitable betting performance.

## Internal test focus

1. Find a player and explain the probability in your own words.
2. Identify the line source, data date, uncertainty range, and model status.
3. Decide whether the information was useful and understandable this week.

