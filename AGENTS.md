## Project

EasyHopper is a Minecraft mod that enhances vanilla hoppers (item filtering, transfer speed, search/extract cooldowns) without adding new blocks, so it can be safely uninstalled. MIT license.

## Architecture

Gradle multi-project, multi-loader layout:

- `common/` — loader-independent logic, Mixins and shared resources, compiled against NeoForm.
- `fabric/` / `neoforge/` — thin entrypoints and platform adapters.

Loader modules compile `common` sources directly via the convention plugins in `buildSrc/`. Platform differences are resolved at runtime through a Java ServiceLoader interface in `common`. Keep gameplay logic in `common`; touch loader modules only for platform integration. All modules use Mojang official mappings.

## Build

- Always use the Gradle wrapper. All versions live in `gradle.properties`; any new property must also be added to the `expandProps` map in `easyhopper-common.gradle` for resource expansion.
- `gradlew build` produces per-loader and universal jars under `target/`. Dev runs are `:<loader>:runClient` / `runServer` with per-module `runs/` directories.

## Automated In-Game Testing

`auto_test/` is a Python suite driving the dev client through the MCTest websocket API; design doc: `TEST_PLAN.md`.

- Run `python auto_test/run_all.py` from the repo root — tests loaders sequentially; scope flags narrow the run. Use the full suite when verifying mod changes, since narrowed runs reallocate test origins. Default config is restored after a run.
- Each test is a declarative `test_*.py` exposing a `SPEC` (per-tick actions/expectations). The engine freezes the world, steps ticks and verifies NBT/entities; no manual setup needed.

## Config & Optional Dependencies

Config is YAML via SnakeYAML, bundled into both loader jars. The client config GUI is a vanilla `Screen` in `common`; Fabric additionally integrates ModMenu.

## Branches & Remotes

One branch per mod + Minecraft version, named `v<modVersion>-mc<mcVersion>`; there is no permanent main branch. Work on the branch matching the target MC version. Remotes: `gitee` and `github`.
