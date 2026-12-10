## Project

EasyHopper is a Minecraft mod that enhances vanilla hoppers (item filtering, transfer speed, search/extract cooldowns) without adding new blocks, so it can be safely uninstalled. MIT license.

## Architecture

Gradle multi-project, multi-loader layout:

- `common/` — all loader-independent logic, Mixins and shared resources (lang files, icon, mixin config). Compiled against NeoForm.
- `fabric/` — thin Fabric entrypoints and platform adapter (Fabric Loom + Fabric API).
- `neoforge/` — thin NeoForge entrypoints and platform adapter (NeoForge ModDev).

Loader modules compile `common` sources directly via the convention plugins in `buildSrc/` (`easyhopper-common`, `easyhopper-loader`). Platform differences are resolved at runtime through a Java ServiceLoader interface defined in `common`. Keep gameplay logic in `common`; touch loader modules only for platform integration.

All modules use Mojang official mappings. A Fabric access widener / NeoForge access transformer in `common/src/main/resources` is enabled automatically when present.

## Build

- Java 25 toolchain; always use the Gradle wrapper (`gradlew`).
- All versions live in `gradle.properties`. Any new property must also be added to the `expandProps` map in `buildSrc/src/main/groovy/easyhopper-common.gradle` (resource template expansion).
- `gradlew build` outputs per-loader jars plus a universal jar (Fabric + NeoForge merged) with sources/javadoc to `target/<version>+mc<mcVersion>/`.
- Dev runs: `gradlew :fabric:runClient` / `:neoforge:runClient` (also `runServer`); game directories are per-module `runs/`.
- `python update_versions.py <mcVersion> [--write]` refreshes dependency versions in `gradle.properties` from upstream APIs (stdlib only).

## Automated In-Game Testing

`auto_test/` contains a Python suite that drives the dev client through the MCTest websocket API (port 25599, dev-only dependency already wired into both loader modules). Design doc with per-tick expectations: `TEST_PLAN.md`.

- Run from the repo root: `python auto_test/run_all.py` — tests Fabric, then NeoForge sequentially, and quits each client afterwards. `--loader fabric|neoforge|both` and `--only A1,B2` narrow the scope.
- Each test is a standalone declarative `test_*.py` exposing a `SPEC` (blocks, per-tick timeline with actions/expectations). The engine freezes the world, steps game ticks and verifies NBT/entities; no manual setup needed.
- Behavior worth knowing: startup timeout is 180s and process death / connection loss fail fast with gradle + game logs printed; `--only` reallocates device origins so layouts differ from a full run — run the full suite when verifying mod changes; default config is restored after a successful run.
- Needs Python 3.12 with `websocket-client`; the game may require `preferredGraphicsBackend: "vulkan"` in the loader's `runs/client/options.txt` (native crash with OpenGL on some NVIDIA drivers).

## Config & Optional Dependencies

Config is YAML via SnakeYAML, bundled into both loader jars. The client config GUI is optional: Cloth Config (preferred) or YACL; Fabric additionally integrates Mod Menu. The mod must remain functional without any of these installed.

## Branches & Remotes

One branch per mod version + Minecraft version, named `v<modVersion>-mc<mcVersion>` (e.g. `v3.2-mc26.3`); there is no permanent main branch. Work on the branch matching the target MC version. Remotes: `gitee` and `github`.