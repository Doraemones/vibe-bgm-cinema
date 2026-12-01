#!/usr/bin/env node
/**
 * Parameterized Playwright + Chromium + FFmpeg renderer for vibe-bgm-cinema.
 * Supports `--mode preview | covers | full` with configurable filenames & frame picks.
 */

import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { chromium } from "playwright";

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".jpg": "image/jpeg",
};

function parseArgs() {
  const args = process.argv.slice(2);
  const res = {
    workdir: ".",
    stage: "stage.html",
    timeline: "timeline.json",
    audio: "audio_master.m4a",
    out: "output.mp4",
    mode: "preview",
    workers: 8,
    picks: "",
  };
  for (let i = 0; i < args.length; i++) {
    const k = args[i];
    const v = args[i + 1];
    if (k === "--workdir" && v) res.workdir = args[++i];
    else if (k === "--stage" && v) res.stage = args[++i];
    else if (k === "--timeline" && v) res.timeline = args[++i];
    else if (k === "--audio" && v) res.audio = args[++i];
    else if (k === "--out" && v) res.out = args[++i];
    else if (k === "--mode" && v) res.mode = args[++i];
    else if (k === "--workers" && v) res.workers = Math.max(1, parseInt(args[++i], 10));
    else if (k === "--picks" && v) res.picks = args[++i];
  }
  res.workdir = path.resolve(res.workdir);
  return res;
}

function startStaticServer(workdir, stageFile) {
  return new Promise((resolve, reject) => {
    const server = http.createServer((req, res) => {
      const cleanPath = decodeURIComponent((req.url || "/").split("?")[0]).replace(/^\/+/, "");
      const target = path.join(workdir, cleanPath || stageFile);
      if (!target.startsWith(workdir) || !fs.existsSync(target) || fs.statSync(target).isDirectory()) {
        res.statusCode = 404;
        res.end("Not Found");
        return;
      }
      const ext = path.extname(target).toLowerCase();
      res.setHeader("Content-Type", MIME[ext] || "application/octet-stream");
      fs.createReadStream(target).pipe(res);
    });
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address();
      resolve({ server, url: `http://127.0.0.1:${addr.port}/${stageFile}` });
    });
  });
}

async function openReadyPage(browser, url, stageFile) {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  await page.goto(url, { waitUntil: "networkidle" });
  await page.waitForFunction(() => window.__STAGE_READY === true || window.__STAGE_ERROR, { timeout: 60000 });
  const err = await page.evaluate(() => window.__STAGE_ERROR || null);
  if (err) throw new Error(`${stageFile} init error: ${err}`);
  return page;
}

function parsePicks(picksStr, duration) {
  if (picksStr.trim()) {
    return picksStr.split(",").map((item, idx) => {
      const [label, secStr] = item.split(":");
      return [label.trim() || `shot_${idx + 1}`, parseFloat(secStr)];
    });
  }
  const ratios = [0.02, 0.08, 0.13, 0.28, 0.45, 0.74, 0.76, 0.93];
  return ratios.map((r, i) => [`0${i + 1}_t${Math.round(r * duration)}s`, Number((r * duration).toFixed(2))]);
}

async function runPreview(url, args, timeline) {
  const outDir = path.join(args.workdir, "_preview_stills");
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch({ headless: true, args: ["--no-sandbox", "--disable-dev-shm-usage"] });
  try {
    const page = await openReadyPage(browser, url, args.stage);
    const picks = parsePicks(args.picks, timeline.duration || 105.9);
    for (const [tag, sec] of picks) {
      await page.evaluate((t) => window.seekTo(t), sec);
      const dst = path.join(outDir, `prev_${tag}.png`);
      await page.screenshot({ path: dst, type: "png" });
      console.log(`Preview -> ${dst}`);
    }
  } finally {
    await browser.close();
  }
}

async function runCovers(url, args) {
  const browser = await chromium.launch({ headless: true, args: ["--no-sandbox", "--disable-dev-shm-usage"] });
  try {
    const page = await openReadyPage(browser, url, args.stage);
    await page.evaluate(() => window.seekTo(11.4, { poster16x9: true }));
    const c16 = path.join(args.workdir, "cover_16x9.jpg");
    await page.screenshot({ path: c16, type: "jpeg", quality: 95 });
    console.log(`Cover 16:9 -> ${c16}`);

    await page.evaluate(() => window.seekTo(16.0, { portrait3x4: true }));
    const tmp3x4 = path.join(args.workdir, "_tmp_3x4_full.jpg");
    const c3x4 = path.join(args.workdir, "cover_3x4.jpg");
    await page.screenshot({ path: tmp3x4, type: "jpeg", quality: 96 });
    const cr = spawnSync("ffmpeg", ["-y", "-loglevel", "error", "-i", tmp3x4, "-vf", "crop=810:1080:555:0", "-q:v", "2", c3x4], { stdio: "inherit" });
    fs.rmSync(tmp3x4, { force: true });
    if (cr.status !== 0) throw new Error(`cover_3x4 crop failed with exit ${cr.status}`);
    console.log(`Cover 3:4 -> ${c3x4}`);
  } finally {
    await browser.close();
  }
}

async function runFull(url, args, timeline) {
  const framesDir = path.join(args.workdir, "_frames_render");
  fs.mkdirSync(framesDir, { recursive: true });
  const totalFrames = timeline.total_frames;
  const fps = timeline.fps;

  console.log(`Rendering ${totalFrames} frames @ ${fps}fps using ${args.workers} Chromium workers...`);
  const browser = await chromium.launch({ headless: true, args: ["--no-sandbox", "--disable-dev-shm-usage"] });
  let completed = 0;
  const t0 = Date.now();

  try {
    const chunkSize = Math.ceil(totalFrames / args.workers);
    const workerPromises = [];
    for (let w = 0; w < args.workers; w++) {
      const fStart = w * chunkSize;
      const fEnd = Math.min(totalFrames, fStart + chunkSize);
      if (fStart >= fEnd) break;
      workerPromises.push(
        (async () => {
          const page = await openReadyPage(browser, url, args.stage);
          for (let f = fStart; f < fEnd; f++) {
            const outPath = path.join(framesDir, `frame_${String(f).padStart(6, "0")}.jpg`);
            if (!fs.existsSync(outPath) || fs.statSync(outPath).size < 2048) {
              await page.evaluate((sec) => window.seekTo(sec), f / fps);
              await page.screenshot({ path: outPath, type: "jpeg", quality: 95 });
            }
            completed++;
            if (completed % 250 === 0 || completed === totalFrames) {
              const dt = ((Date.now() - t0) / 1000).toFixed(1);
              console.log(`[Render] ${completed}/${totalFrames} (${((100 * completed) / totalFrames).toFixed(1)}%) | elapsed=${dt}s`);
            }
          }
          await page.close();
        })()
      );
    }
    await Promise.all(workerPromises);
  } finally {
    await browser.close();
  }

  const outMp4 = path.join(args.workdir, args.out);
  const audioPath = path.join(args.workdir, args.audio);
  console.log(`Muxing 1080p${fps} + ${args.audio} via FFmpeg...`);
  const res = spawnSync(
    "ffmpeg",
    [
      "-y", "-loglevel", "error",
      "-framerate", String(fps),
      "-i", path.join(framesDir, "frame_%06d.jpg"),
      "-i", audioPath,
      "-map", "0:v:0", "-map", "1:a:0",
      "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
      "-c:a", "copy",
      "-movflags", "+faststart", "-shortest",
      outMp4,
    ],
    { stdio: "inherit" }
  );
  if (res.status !== 0) {
    throw new Error(`FFmpeg mux failed with exit ${res.status}`);
  }
  console.log(`FINAL MP4 READY -> ${outMp4} (${(fs.statSync(outMp4).size / 1048576).toFixed(2)} MB)`);
}

async function main() {
  const args = parseArgs();
  const timeline = JSON.parse(fs.readFileSync(path.join(args.workdir, args.timeline), "utf-8"));
  const { server, url } = await startStaticServer(args.workdir, args.stage);
  try {
    if (args.mode === "preview") {
      await runPreview(url, args, timeline);
    } else if (args.mode === "covers") {
      await runCovers(url, args);
    } else {
      await runFull(url, args, timeline);
    }
  } finally {
    server.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
