<!-- BEGIN AUTO-GENERATED HEADER -->

[![Release](https://img.shields.io/github/v/release/natekspencer/ha-pentair?style=for-the-badge)](https://github.com/natekspencer/ha-pentair/releases)
[![Marketplace Badge](https://img.shields.io/badge/Marketplace-custom-41BDF5.svg?style=for-the-badge)](https://my.home-assistant.io/redirect/hacs_repository/?owner=natekspencer&repository=ha-pentair&category=integration)
[![Buy Me A Coffee/Beer](https://img.shields.io/badge/Buy_Me_A_☕/🍺-F16061?style=for-the-badge&logo=ko-fi&logoColor=white&labelColor=grey)](https://ko-fi.com/natekspencer)
[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor_💜-6f42c1?style=for-the-badge&logo=github&logoColor=white&labelColor=grey)](https://github.com/sponsors/natekspencer)

![Downloads](https://img.shields.io/github/downloads/natekspencer/ha-pentair/total?style=flat-square)
![Latest Downloads](https://img.shields.io/github/downloads/natekspencer/ha-pentair/latest/total?style=flat-square)

<!-- END AUTO-GENERATED HEADER -->

<picture>
  <img alt="Pentair logo" src="custom_components/pentair_cloud/brand/logo.png">
</picture>

# Pentair Home for Home Assistant

Home Assistant integration for Pentair Home devices.

<!-- BEGIN AUTO-GENERATED INSTALLATION -->

<!-- ha-marketplace:exclude-start -->

## ⬇️ Installation

### Marketplace (Recommended)

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=natekspencer&repository=ha-pentair&category=integration)

1. Use the **My Home Assistant** badge above and confirm adding `natekspencer/ha-pentair` as a custom repository
2. Search for `Pentair Home` in **Settings** > **Marketplace** and select it
3. Select **Install**
4. Restart Home Assistant if prompted

> ℹ️ Requires Home Assistant 2026.1 or later. On versions before 2026.11, set up [HACS](https://hacs.xyz/docs/use/) first. The badge then opens HACS instead: add `natekspencer/ha-pentair` as a custom repository in HACS if it isn't offered, then search for `Pentair Home`, select **Download**, and restart Home Assistant.

### Manual

If you prefer manual installation:

1. Download or clone this repository
2. Copy the `custom_components/pentair_cloud` folder to your Home Assistant `custom_components` directory
3. Restart Home Assistant

> ⚠️ Manual installation will not provide automatic update notifications. Marketplace installation is recommended unless you have a specific need.

<!-- ha-marketplace:exclude-end -->

## ➕ Setup

Once installed, you can set up the integration by clicking on the following badge:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=pentair_cloud)

Alternatively:

1. Go to [Settings > Devices & services](https://my.home-assistant.io/redirect/integrations/)
2. In the bottom-right corner, select **Add integration**
3. Type `Pentair Home` and select the **Pentair Home** integration
4. Follow the instructions to add the integration to your Home Assistant
<!-- END AUTO-GENERATED INSTALLATION -->

## 🎛️ Pump controls (this fork)

For IntelliFlo3 VSF pumps (`IF31`) this fork adds controls on top of the sensors:

- **`Pump` switch**: the app's stop button. Off stops the pump and keeps its schedule from starting it until it is turned back on.
- **`<program> program` switches**, one per program you set up in the Pentair Home app. On while the pump runs that program. Turning one on starts it in place of whatever is running; turning it off hands the pump back to its schedule, which may keep it running. Use the `Pump` switch to stop it.
- **`<program> target flow` / `target speed` numbers**, one per program, in gallons per minute or percent of maximum speed, within the pump's own limits.
- **Readable sensors**: `Active program` (name, or `Stopped` / `Idle`), `Flow` (gal/min), `Motor speed` (%), `Power` (W), `Pressure` (psi), `Program time remaining`, plus diagnostic `Alarm`, `Drive temperature`, `Power stage temperature` and `Supply voltage`. They keep the entity ids of the raw sensors they replace. The pump's other raw fields (about 300, mostly program settings and firmware details) are disabled; enable any you need under the device's entities.

Changes go through the same unofficial Pentair cloud API the app uses, so Pentair could change or break them. Start and stop send the same fields as the app; setting a target flow has not been confirmed on every pump yet.


---

<!-- BEGIN AUTO-GENERATED FOOTER -->

## ❤️ Support Me

I maintain this Home Assistant integration in my spare time. If you find it useful, consider supporting development:

- 💜 [Sponsor me on GitHub](https://github.com/sponsors/natekspencer)
- ☕ [Buy me a coffee / beer](https://ko-fi.com/natekspencer)
- 💸 [PayPal (direct support)](https://www.paypal.com/paypalme/natekspencer)
- ⭐ [Star this project](https://github.com/natekspencer/ha-pentair)
- 📦 If you’d like to support in other ways, such as donating hardware for testing, feel free to [reach out to me](https://github.com/natekspencer)

## 📈 Star History

[![Star History Chart](https://api.star-history.com/svg?repos=natekspencer/ha-pentair)](https://www.star-history.com/#natekspencer/ha-pentair)

<!-- END AUTO-GENERATED FOOTER -->
