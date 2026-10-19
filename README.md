# GRT Miller Stability

A plugin for GRT (Gordon's Reloading Tool) and GRTMultiPlatform. It computes the Miller gyroscopic stability
factor (SG) for a bullet, barrel and atmosphere, and the twist rate a bullet needs.

- Don Miller's twist rule (Precision Shooting, March 2005), the same public formula the Berger and JBM twist
  calculators use, with velocity and temperature/pressure corrections and an optional plastic-tip correction.
- Reads the bullet from the load open in GRT, and the muzzle velocity from GRT's results or an exported
  simulation JSON.
- Windows, macOS (Apple silicon and Intel, macOS 11 and newer) and Linux x64.

## Install

GRTMultiPlatform ships with this plugin. For GRT on Windows: download the zip from [Releases](../../releases),
close GRT, replace `%USERPROFILE%\GordonsReloadingTool\plugins\MillerStabilityPy` with the folder from the zip,
then start GRT. Start the plugin from GRT's toolbar or Plugins menu; run on its own it only says to start it
from there.

Building from source: [BUILD.md](BUILD.md). Changes: [CHANGELOG.txt](CHANGELOG.txt).

Stability factors are estimates. Check them against your own results.

## Licence

MIT, © 2026 XquiziT Arms; see [LICENSE](LICENSE). Not affiliated with GRT or grtools.de.
