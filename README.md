# Data Guardian

**Protect your Blender data from being silently deleted.**

Blender automatically purges "orphan data" — any data-block (animations, materials, etc.) not actively assigned to something in your scene. This happens silently when you save, and many users have lost hours of work to this system.

Data Guardian automatically applies fake user protection to your data, ensuring nothing gets deleted unexpectedly.

---

## Features

- **Auto-protect on save** — Protects data before every save
- **Auto-protect on create** — Protects new data as it's created (optional)
- **Supports 20+ data types** — Actions, materials, node groups, meshes, and more
- **Quick presets** — One-click setup for animators or artists
- **Status indicator** — See protection status at a glance
- **Session history** — Track what was protected and when

---

## Installation

### Blender 4.2+ / 5.0 (Recommended)

1. Download `data_guardian_v1.1.0.zip`
2. Open **Edit → Preferences → Get Extensions**
3. Click the dropdown arrow (top right) → **Install from Disk...**
4. Select the zip file

### Legacy Install

1. Download `data_guardian_v1.1.0.zip`
2. Open **Edit → Preferences → Add-ons**
3. Click **Install...** and select the zip file
4. Enable the checkbox

---

## Usage

Open any 3D Viewport, press `N` to open the sidebar, and click the **Data Guardian** tab.

<img src="resources/panel_main.png" alt="Main panel showing status, toggles, and preset buttons" width="400">

### Quick Start

| Workflow | Action |
|----------|--------|
| Animator | Click **Animator** preset |
| 3D Artist | Click **Artist** preset |
| Everything | Click **All** preset |

That's it. Auto-protect on save is enabled by default.

### Status Indicator

The panel header shows your current protection status:

| Icon | Meaning |
|------|---------|
| ✓ | All protected |
| ⚠ | Unprotected data exists |
| ✕ | No protection enabled |

---

## Settings

### General

| Setting | Description | Default |
|---------|-------------|---------|
| Auto-Protect on Save | Protect data before every save | On |
| Auto-Protect on Create | Protect new data as it's created (checks every 10s) | Off |
| Show Popup Notifications | Show popup when data is protected | On |

### Protected Data Types

<img src="resources/panel_data_types.png" alt="Protected Data Types panel expanded" width="400">

Expand **Protected Data Types** to toggle individual categories:

**Animation:** Actions, Movie Clips

**Materials & Shading:** Materials, Node Groups, Textures, Images, Worlds, Lights

**Geometry:** Meshes, Curves, Armatures, Lattices, Metaballs, Cameras, Objects

**Other:** Brushes, Palettes, Texts, Particle Systems, Fonts, Masks

---

## Buttons

| Button | Description |
|--------|-------------|
| **Protect All Now** | Immediately protect all data in enabled categories |
| **Check Orphan Data** | Scan and show what's at risk |
| **Show History** | View protection actions this session |
| **Clear Fake Users** | Remove protection (use with caution) |

---

## FAQ

**Why use this instead of manually clicking the shield icon?**

You'd have to remember to do it for every single action, material, and node group you create. This automates it.

**Does this affect exports (FBX, GLTF)?**

No. Fake user is a Blender-internal flag only.

**Will this slow down Blender?**

No. The save check is instant. The create timer only runs every 10 seconds and skips work if nothing changed.

**How do I delete data I no longer need?**

Either manually remove fake user from individual items, or use **Clear Fake Users** in the Advanced panel, then purge orphan data normally.

---

## Compatibility

- Blender 4.2+
- Blender 5.0+

---

## License

MIT License — free to use, modify, and distribute.

---

## Credits

Created by desuqcafe