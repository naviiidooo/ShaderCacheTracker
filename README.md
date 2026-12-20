# Shader Cache Tracker

A Windows desktop utility to associate NVIDIA/DirectX shader-cache files with game sessions.

## How to use
1. Enter a game name and click **Start recording**.
2. Play the game.
3. Return to the app and click **Finish & save**.
4. Select a saved game to inspect its captured cache files.
5. Open a cache folder or delete the recorded cache files for that game.

The app monitors these known locations when present: D3DSCache, NVIDIA DXCache, GLCache, NV_Cache, and ComputeCache. It stores its library in `%LOCALAPPDATA%\ShaderCacheTracker\games.json`.

Deletion is limited to exact files recorded during sessions, validates that each path is still inside a known cache root, and preserves files also associated with another saved game.

## Build
GitHub Actions builds a standalone Windows executable on pushes to `main` and manual workflow runs. Download the `ShaderCacheTracker-Windows` artifact from the completed workflow run.
