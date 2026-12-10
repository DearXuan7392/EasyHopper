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

## Config & Optional Dependencies

Config is YAML via SnakeYAML, bundled into both loader jars. The client config GUI is optional: Cloth Config (preferred) or YACL; Fabric additionally integrates Mod Menu. The mod must remain functional without any of these installed.

## Branches & Remotes

One branch per mod version + Minecraft version, named `v<modVersion>-mc<mcVersion>` (e.g. `v3.2-mc26.3`); there is no permanent main branch. Work on the branch matching the target MC version. Remotes: `gitee` and `github`.