# pet-tracker

Open-source hardware and app for real-time GPS pet tracking.

> **Status: early development (work in progress).** This repository does not contain hardware designs, firmware, or app code yet. We are defining the architecture and evaluating components. Expect everything here, including this README, to change.

## Why

Most GPS pet trackers on the market are closed systems: proprietary hardware, opaque firmware, a closed cloud service you cannot inspect, and a monthly subscription required for the device to do anything useful. If the vendor changes its pricing or shuts down its servers, the tracker stops working. Meanwhile, your pet's location history, which is effectively a map of where you live and walk every day, is handled with no visibility into how it is stored, processed, or shared.

pet-tracker aims to be an open alternative:

- **Transparent:** schematics, PCB layouts, enclosure files, firmware, backend, and app are all published as open source.
- **Privacy-first:** location data belongs to the owner. The backend code that stores and processes it is open source and open to review.
- **No lock-in:** open protocols, open data formats, and an open-source backend keep your data portable, with no mandatory subscription.
- **Hackable:** built to be understood, repaired, modified, and extended.

## Architecture

The planned system has four parts: the collar hardware, its firmware, a backend telemetry service, and a companion app. Concrete technology choices (microcontroller, GNSS module, radio, backend stack, app framework) are still being evaluated, so the diagram below describes responsibilities rather than specific implementations.

```mermaid
flowchart LR
    subgraph collar["Collar device"]
        gnss["GNSS receiver"]
        mcu["MCU + firmware"]
        radio["Wireless radio"]
        power["Battery + power management"]
        gnss --> mcu
        power --> mcu
        mcu --> radio
    end

    backend["Backend / telemetry service"]
    app["Companion app"]

    radio -- "position + device telemetry" --> backend
    backend -. "configuration updates" .-> radio
    backend -- "live location, history, alerts" --> app
    app -- "safe zones, device settings" --> backend
```

| Component | Responsibility |
| --- | --- |
| **Collar hardware** | Small, lightweight, weather-resistant device worn on the collar. Combines a GNSS receiver, microcontroller, wireless radio, battery, and charging circuitry. |
| **Firmware** | Acquires position fixes, manages power states, buffers data while offline, and reports location and device telemetry (battery level, signal quality) to the backend. |
| **Backend / telemetry service** | Ingests and stores location data, evaluates geofences, triggers alerts, and exposes an API for clients. Hosted by the project, with an open-source codebase. |
| **Companion app** | Shows live location and history on a map, manages safe zones, delivers notifications, and configures the device. |

### Open design questions

These are the main decisions to settle in Phase 1. Input is welcome (see [Contributing](#contributing)).

- **Connectivity:** cellular (e.g. LTE-M or NB-IoT), LoRaWAN, BLE, or a combination. The trade-offs are range, coverage, power consumption, and recurring cost: cellular requires a SIM and data plan, while LoRaWAN depends on gateway coverage.
- **Microcontroller and GNSS module:** power profile, time to first fix, availability, and openness of the toolchain.
- **Power budget:** battery chemistry and capacity versus size and weight, and target battery life at a given reporting interval.
- **Device protocol and backend stack:** transport and message format between device and server, and storage for time-series location data.
- **App platform:** native versus cross-platform, and whether a web client should come first.
- **Enclosure:** size, weight, ingress protection, collar attachment, and ease of manufacturing.

## Research

Early Phase 1 findings and component trade-offs used to inform hardware selection and power budgeting.

### Single-band GNSS power consumption and battery life

In **continuous tracking mode (1 Hz)**, single-band (L1) GNSS receivers fall into two broad power tiers:

- **Ultra-low-power / wearable class:** **6–30 mW**.
- **Standard / older modules (or designs without an internal buck converter):** **65–120 mW**.

#### Reference figures (datasheet typical, 1 Hz continuous tracking)

| Receiver / Module | Supply | Typical Power | Notes |
| --- | --- | --- | --- |
| **Sony CXD5605** | 1.8 V | ~6 mW | Ultra-low-power L1 benchmark |
| **u-blox MAX-M10S / MIA-M10Q** | 1.8 V / 3.0 V | ~16–30 mW | Integrated DC/DC; ~16 mW GPS-only up to ~25–30 mW with 4 constellations |
| **u-blox NEO-M8N** | 3.0 V | ~69–90 mW | 23–30 mA depending on active constellations |
| **Quectel LC76G** (Airoha AG3352) | 3.3 V | ~79–112 mW | 24–34 mA depending on variant and active constellations |

#### Real-world power budget factors

- **Concurrent constellations:** tracking 3–4 constellations (GPS + Galileo + BeiDou + GLONASS) improves urban/canopy fixes but typically increases draw by 30–60% over GPS-only.
- **Active antennas:** an external active antenna or LNA adds ~10–30 mW; a passive antenna with an internal LNA avoids this overhead.
- **Acquisition vs. tracking:** cold starts and weak indoor signals draw more power than open-sky continuous tracking.
- **Regulation losses:** powering a 1.8 V GNSS chip from a 3.7 V LiPo through an LDO wastes ~50% of the energy as heat; power budgets should be calculated at the battery, using a buck converter (or a module with one integrated).

#### Estimated battery life (GNSS only, continuous tracking)

Assuming a **3.7 V LiPo** and **~85% effective usable energy** (accounting for DC/DC efficiency and usable battery capacity):

| LiPo Battery | Usable Energy (~85%) | ~6 mW GNSS | ~25 mW GNSS | ~85 mW GNSS |
| --- | --- | --- | --- | --- |
| **300 mAh** (cats / small dogs) | ~940 mWh | ~6.5 days (157 h) | ~1.6 days (38 h) | ~11 h |
| **500 mAh** (medium collar) | ~1570 mWh | ~11 days (262 h) | ~2.6 days (63 h) | ~18.5 h |
| **1000 mAh** (medium / large dogs) | ~3150 mWh | ~22 days (524 h) | ~5.2 days (126 h) | ~1.5 days (37 h) |

#### Full-system takeaway

In a real collar (e.g. a **500 mAh** LiPo with a **~25 mW** GNSS receiver), the MCU and wireless radio significantly reduce continuous runtime:

- **Continuous tracking + LoRaWAN** (reporting every 30–60 s, ~30–35 mW total): **~45–50 h (~2 days)**.
- **Continuous tracking + LTE-M / NB-IoT** (reporting every 30–60 s, ~45–75 mW total): **~20–35 h (~1–1.5 days)**.

To achieve multi-day or multi-week battery life, the collar should default to **duty-cycled tracking** (sleeping at <0.5 mW when stationary via an accelerometer or at home via known Wi-Fi/BLE, and taking periodic hot fixes every 1–5 min while moving, averaging ~2–8 mW → **~1–3 weeks** on 500 mAh) and reserve continuous 1 Hz tracking for an on-demand **live / lost-pet mode**.

## Planned features

- **Real-time GPS tracking:** live position on a map with a configurable reporting interval.
- **Geofencing and safe zones:** define areas such as your home or yard and get alerted when your pet leaves or returns.
- **Location history:** review past positions and routes over time.
- **Power-efficient design:** duty cycling, low-power sleep states, and adaptive reporting (for example, reporting less often while the pet is at rest) to maximize battery life.
- **Battery monitoring:** battery level reporting and low-battery alerts.
- **Open hardware:** schematics, PCB layout, bill of materials, and enclosure design files published alongside the code.
- **Open-source backend:** hosted by the project for convenience, with the full server codebase published openly.
- **No mandatory subscription:** no vendor subscription is required to use the device or software. If a cellular radio is chosen, you would still need a data plan from a carrier of your choice.

## Roadmap

### Phase 1: Architecture and hardware selection

- [ ] Define requirements: battery life, size and weight, range, and location accuracy
- [ ] Evaluate connectivity options and choose an approach
- [ ] Select the microcontroller, GNSS module, and power components
- [ ] Define the device-to-backend protocol and data model
- [ ] Document architecture decisions and their trade-offs

### Phase 2: Hardware prototype and firmware MVP

- [ ] Build a prototype from development kits
- [ ] Design and assemble the first custom PCB revision
- [ ] Implement firmware for position acquisition, power management, and data reporting
- [ ] Measure power consumption and validate battery life estimates

### Phase 3: Backend and companion app MVP

- [ ] Implement telemetry ingestion and storage
- [ ] Implement geofencing and alerting
- [ ] Build the companion app: live map, location history, safe zone management, and notifications
- [ ] Deploy and operate the hosted backend service

### Phase 4: Field testing, enclosure, and initial release

- [ ] Design the enclosure, including weatherproofing and collar attachment
- [ ] Field-test with real pets across different environments
- [ ] Publish hardware design files, bill of materials, and a build guide
- [ ] Tag the first release

## Contributing

The project is in its early design phase, which makes this the best time to shape its direction. We are especially interested in:

- Feedback on the architecture and the open design questions above
- Experience with low-power GNSS, cellular or LoRa radios, and battery-powered wearables
- Use cases and feature requests from pet owners
- Prior art and related open-source projects worth learning from

To share ideas, ask questions, or start an architecture discussion, open an issue at [github.com/lambdaclass/pet-tracker/issues](https://github.com/lambdaclass/pet-tracker/issues). Contribution guidelines will be added once there is code to contribute to.

## License

This project is licensed under the MIT License. The license applies to the entire project, including hardware design files, firmware, backend, and companion app.
