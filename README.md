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
