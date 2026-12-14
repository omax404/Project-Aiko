# Runtime Media Assets (`aiko-app`)

Large binary assets (Live2D `.moc3` meshes, texture atlases, sticker PNG packs, and `.mp4`/`.webm` background/splash videos) are intentionally excluded from Git to keep repository clones fast and lean.

To hydrate all local Live2D Vivian and sticker assets from the `v2-legacy-archive` tag on a fresh clone:

```powershell
git checkout v2-legacy-archive -- aiko-app/public/live2d aiko-app/public/stickers aiko-app/public/assets
Copy-Item aiko-app/src/assets/ui/splash-video.mp4 aiko-app/public/assets/splash-video.mp4 -ErrorAction SilentlyContinue
```
