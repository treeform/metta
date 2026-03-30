#!/usr/bin/env node
import fs from "fs/promises";
import fsSync from "fs";
import path from "path";
import { execFileSync } from "child_process";
import { fileURLToPath } from "url";

import { getYoutubeUrl, videos } from "../../app/(main)/media/videos";

type MediaVideo = (typeof videos)[number];

type ElevenLabsWord = {
  text: string;
  start: number;
  end: number;
  type: string;
  speaker_id?: string | null;
};

type ElevenLabsTranscript = {
  text: string;
  words?: ElevenLabsWord[];
  transcription_id?: string;
  language_code?: string;
};

type TranscriptParagraph = {
  start: number;
  text: string;
  speakerId: string | null;
};

const SCRIPT_DIR = path.dirname(fileURLToPath(import.meta.url));
const WEBSITE_ROOT = path.resolve(SCRIPT_DIR, "../../..");
const REPO_ROOT = path.resolve(WEBSITE_ROOT, "..", "..");
const NOTES_DIR = path.resolve(
  WEBSITE_ROOT,
  "src/app/(main)/recyclopedia/notes",
);
const CACHE_ROOT = path.resolve(SCRIPT_DIR, "talks-cache");

function slugify(value: string): string {
  return value
    .toLowerCase()
    .replace(/&/g, "and")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

function getTalkTitle(video: MediaVideo): string {
  return `Softmax Talk: ${video.title}`;
}

function getTalkSlug(video: MediaVideo): string {
  return `softmax-talk-${slugify(video.title)}`;
}

function getTalksIndexTitle(): string {
  return "Softmax Talks Index";
}

function getTalksIndexSlug(): string {
  return "softmax-talks-index";
}

function getCacheDir(video: MediaVideo): string {
  return path.join(CACHE_ROOT, video.youtubeId);
}

function getVideoCachePath(video: MediaVideo): string {
  return path.join(getCacheDir(video), "video.mp4");
}

function getAudioCachePath(video: MediaVideo): string {
  return path.join(getCacheDir(video), "audio.mp3");
}

function getTranscriptCachePath(video: MediaVideo): string {
  return path.join(getCacheDir(video), "elevenlabs-transcript.json");
}

function getSpeakerMappingsPath(video: MediaVideo): string {
  return path.join(getCacheDir(video), "speaker-mappings.json");
}

async function getSpeakerMappings(
  video: MediaVideo,
): Promise<Record<string, string>> {
  try {
    const text = await fs.readFile(getSpeakerMappingsPath(video), "utf8");
    return JSON.parse(text) as Record<string, string>;
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") {
      return {};
    }
    throw error;
  }
}

function formatIsoDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    throw new Error(`Could not parse date: ${value}`);
  }
  return date.toISOString().slice(0, 10);
}

function formatPeriod(value: string): string {
  const date = new Date(value);
  const month = date.toLocaleDateString("en-US", { month: "short" });
  const year = date.toLocaleDateString("en-US", { year: "2-digit" });
  return `${month} '${year}`;
}

function formatListDate(value: string): string {
  const date = new Date(value);
  return date.toLocaleDateString("en-US", {
    month: "short",
    year: "numeric",
  });
}

function escapeYaml(value: string): string {
  return JSON.stringify(value);
}

function escapeMdxInline(value: string): string {
  return value
    .replace(/\\/g, "\\\\")
    .replace(/</g, "&lt;")
    .replace(/{/g, "\\{")
    .replace(/}/g, "\\}");
}

function formatTimestamp(seconds: number): string {
  const rounded = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(rounded / 3600);
  const minutes = Math.floor((rounded % 3600) / 60);
  const secs = rounded % 60;

  if (hours > 0) {
    return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }

  return `${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function buildYoutubeTimestampUrl(video: MediaVideo, seconds: number): string {
  return `${getYoutubeUrl(video)}&t=${Math.max(0, Math.floor(seconds))}s`;
}

function cleanTranscriptText(value: string): string {
  return value
    .replace(/\s+([,.;:!?])/g, "$1")
    .replace(/\(\s+/g, "(")
    .replace(/\s+\)/g, ")")
    .replace(/\s+/g, " ")
    .trim();
}

function getParagraphText(words: ElevenLabsWord[]): string {
  return cleanTranscriptText(words.map((item) => item.text).join(""));
}

function getParagraphDuration(words: ElevenLabsWord[]): number {
  if (words.length === 0) {
    return 0;
  }
  return words[words.length - 1].end - words[0].start;
}

function isAudioEvent(word: ElevenLabsWord): boolean {
  return word.type === "audio_event";
}

function isSentenceEnding(text: string): boolean {
  return /[.!?]["')\]]?$/.test(text);
}

function shouldHardBreak(
  currentWords: ElevenLabsWord[],
  previousWord: ElevenLabsWord | null,
  word: ElevenLabsWord,
): boolean {
  if (currentWords.length === 0 || previousWord === null) {
    return false;
  }

  if (word.speaker_id !== previousWord.speaker_id) {
    return true;
  }

  if (word.start - previousWord.end > 1.8) {
    return true;
  }

  if (isAudioEvent(word) || isAudioEvent(previousWord)) {
    return true;
  }

  return false;
}

function shouldSoftBreak(
  currentWords: ElevenLabsWord[],
  nextWord: ElevenLabsWord,
): boolean {
  if (currentWords.length === 0) {
    return false;
  }

  const currentText = getParagraphText(currentWords);
  const currentDuration = getParagraphDuration(currentWords);
  const nextIsAudioEvent = isAudioEvent(nextWord);

  if (nextIsAudioEvent) {
    return true;
  }

  if (currentText.length > 520) {
    return true;
  }

  if (isSentenceEnding(currentText) && currentText.length >= 180) {
    return true;
  }

  if (isSentenceEnding(currentText) && currentDuration >= 18) {
    return true;
  }

  return currentDuration >= 28 && currentText.length >= 140;
}

function buildParagraph(words: ElevenLabsWord[]): TranscriptParagraph | null {
  const text = getParagraphText(words);
  if (!text) {
    return null;
  }

  return {
    start: words[0].start,
    text,
    speakerId: words[0].speaker_id ?? null,
  };
}

function shouldMergeParagraphs(
  previous: TranscriptParagraph,
  current: TranscriptParagraph,
): boolean {
  if (previous.speakerId !== current.speakerId) {
    return false;
  }

  const previousEndSentence = isSentenceEnding(previous.text);
  const currentShort = current.text.length <= 80;
  const previousShort = previous.text.length <= 80;

  if (currentShort && !previousEndSentence) {
    return true;
  }

  if (previousShort && current.text.length <= 180) {
    return true;
  }

  return false;
}

function mergeParagraphs(
  paragraphs: TranscriptParagraph[],
): TranscriptParagraph[] {
  const merged: TranscriptParagraph[] = [];

  for (const paragraph of paragraphs) {
    const previous = merged[merged.length - 1];
    if (previous && shouldMergeParagraphs(previous, paragraph)) {
      previous.text = cleanTranscriptText(`${previous.text} ${paragraph.text}`);
      continue;
    }
    merged.push({ ...paragraph });
  }

  return merged;
}

function buildTimestampedParagraphs(
  transcript: ElevenLabsTranscript,
): TranscriptParagraph[] {
  const words = transcript.words ?? [];
  const paragraphs: TranscriptParagraph[] = [];
  let currentWords: ElevenLabsWord[] = [];
  let previousWord: ElevenLabsWord | null = null;

  for (const word of words) {
    if (
      shouldHardBreak(currentWords, previousWord, word) &&
      currentWords.length
    ) {
      const paragraph = buildParagraph(currentWords);
      if (paragraph) {
        paragraphs.push(paragraph);
      }
      currentWords = [];
    }

    currentWords.push(word);

    if (shouldSoftBreak(currentWords, word)) {
      const paragraph = buildParagraph(currentWords);
      if (paragraph) {
        paragraphs.push(paragraph);
      }
      currentWords = [];
      previousWord = null;
      continue;
    }

    previousWord = word;
  }

  if (currentWords.length) {
    const paragraph = buildParagraph(currentWords);
    if (paragraph) {
      paragraphs.push(paragraph);
    }
  }

  if (paragraphs.length > 0) {
    return mergeParagraphs(paragraphs);
  }

  return transcript.text
    .split(/\n{2,}/)
    .map((text) => cleanTranscriptText(text))
    .filter(Boolean)
    .map((text) => ({ start: 0, text, speakerId: null }));
}

function getSpeakerLabel(
  speakerId: string | null,
  explicitLabels: Record<string, string> | undefined,
  speakerLabelMap: Map<string, string>,
): string | null {
  if (!speakerId) {
    return null;
  }

  const explicit = explicitLabels?.[speakerId];
  if (explicit) {
    return explicit;
  }

  let label = speakerLabelMap.get(speakerId);
  if (!label) {
    label = `Speaker ${speakerLabelMap.size + 1}`;
    speakerLabelMap.set(speakerId, label);
  }
  return label;
}

function ensureTalkCacheDir(video: MediaVideo) {
  fsSync.mkdirSync(getCacheDir(video), { recursive: true });
}

function runCommand(
  cmd: string,
  args: string[],
  options?: {
    stdoutFile?: string;
    env?: NodeJS.ProcessEnv;
  },
) {
  if (options?.stdoutFile) {
    const fd = fsSync.openSync(options.stdoutFile, "w");
    try {
      execFileSync(cmd, args, {
        cwd: REPO_ROOT,
        stdio: ["ignore", fd, "pipe"],
        env: options.env,
      });
    } finally {
      fsSync.closeSync(fd);
    }
    return;
  }

  execFileSync(cmd, args, {
    cwd: REPO_ROOT,
    stdio: "pipe",
    encoding: "utf8",
    maxBuffer: 50 * 1024 * 1024,
    env: options?.env,
  });
}

function ensureVideoDownloaded(video: MediaVideo, forceRefresh: boolean) {
  const videoPath = getVideoCachePath(video);
  if (!forceRefresh && fsSync.existsSync(videoPath)) {
    return;
  }

  ensureTalkCacheDir(video);
  runCommand(
    "uv",
    [
      "run",
      "--with",
      "streamlink",
      "streamlink",
      "--stdout",
      getYoutubeUrl(video),
      "best",
    ],
    { stdoutFile: videoPath },
  );
}

function ensureAudioExtracted(video: MediaVideo, forceRefresh: boolean) {
  const audioPath = getAudioCachePath(video);
  if (!forceRefresh && fsSync.existsSync(audioPath)) {
    return;
  }

  ensureVideoDownloaded(video, forceRefresh);
  runCommand("ffmpeg", [
    "-y",
    "-i",
    getVideoCachePath(video),
    "-vn",
    "-acodec",
    "libmp3lame",
    "-ar",
    "44100",
    "-ac",
    "2",
    audioPath,
  ]);
}

function getElevenLabsApiKey(): string {
  return execFileSync(
    "aws",
    [
      "secretsmanager",
      "get-secret-value",
      "--secret-id",
      "elevenlabs/api-key",
      "--query",
      "SecretString",
      "--output",
      "text",
    ],
    {
      cwd: REPO_ROOT,
      encoding: "utf8",
    },
  ).trim();
}

function ensureElevenLabsTranscript(video: MediaVideo, forceRefresh: boolean) {
  const transcriptPath = getTranscriptCachePath(video);
  if (!forceRefresh && fsSync.existsSync(transcriptPath)) {
    return;
  }

  ensureAudioExtracted(video, forceRefresh);
  const pythonCode = `
import os
from pathlib import Path
from elevenlabs import ElevenLabs

client = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])
audio_path = Path(os.environ["AUDIO_PATH"])
out_path = Path(os.environ["TRANSCRIPT_PATH"])

with audio_path.open("rb") as f:
    result = client.speech_to_text.convert(
        model_id="scribe_v1",
        file=f,
        language_code="eng",
        diarize=True,
        num_speakers=2,
        timestamps_granularity="word",
    )

out_path.write_text(result.model_dump_json(), encoding="utf-8")
print(out_path)
`.trim();

  runCommand(
    "uv",
    ["run", "--with", "elevenlabs", "python", "-c", pythonCode],
    {
      env: {
        ...process.env,
        ELEVENLABS_API_KEY: getElevenLabsApiKey(),
        AUDIO_PATH: getAudioCachePath(video),
        TRANSCRIPT_PATH: transcriptPath,
      },
    },
  );
}

async function getTranscript(video: MediaVideo, forceRefresh: boolean) {
  ensureElevenLabsTranscript(video, forceRefresh);
  const transcriptText = await fs.readFile(
    getTranscriptCachePath(video),
    "utf8",
  );
  return JSON.parse(transcriptText) as ElevenLabsTranscript;
}

function buildNoteContent(
  video: MediaVideo,
  transcript: ElevenLabsTranscript,
  explicitSpeakerLabels: Record<string, string> | undefined,
): string {
  const paragraphs = buildTimestampedParagraphs(transcript);
  const youtubeUrl = getYoutubeUrl(video);
  const isoDate = formatIsoDate(video.date);
  const period = formatPeriod(video.date);
  const listDate = formatListDate(video.date);
  const speakerLabelMap = new Map<string, string>();

  const body = [
    "---",
    `title: ${escapeYaml(getTalkTitle(video))}`,
    `snippet: ${escapeYaml(`${video.source} talk transcript imported from the Softmax media archive.`)}`,
    `date: ${isoDate}`,
    `period: ${escapeYaml(period)}`,
    'author: "Softmax"',
    `listDate: ${escapeYaml(listDate)}`,
    "related:",
    `  - label: ${escapeYaml(getTalksIndexTitle())}`,
    `    href: ${escapeYaml(`/recyclopedia/${getTalksIndexSlug()}`)}`,
    "---",
    "",
    `Imported from the **${escapeMdxInline(video.source)}** talk on [the Softmax media page](/media).`,
    "",
    `Watch on YouTube: [${escapeMdxInline(youtubeUrl)}](${youtubeUrl})`,
    "",
    "## Description",
    "",
    escapeMdxInline(video.description),
    "",
    "## Full Transcript",
    "",
    ...paragraphs.flatMap((paragraph) => [
      `**[${formatTimestamp(paragraph.start)}](${buildYoutubeTimestampUrl(video, paragraph.start)})${(() => {
        const label = getSpeakerLabel(
          paragraph.speakerId,
          explicitSpeakerLabels,
          speakerLabelMap,
        );
        return label ? ` · ${label}` : "";
      })()}** ${escapeMdxInline(paragraph.text)}`,
      "",
    ]),
  ];

  return `${body.join("\n").trim()}\n`;
}

function buildTalksIndexContent(selectedVideos: MediaVideo[]): string {
  const sortedVideos = [...selectedVideos].sort(
    (a, b) => new Date(b.date).getTime() - new Date(a.date).getTime(),
  );

  const body = [
    "---",
    `title: ${escapeYaml(getTalksIndexTitle())}`,
    'snippet: "Index of imported Softmax media talks and transcripts."',
    'excerpt: "A running index of talk transcripts imported from the Softmax media page."',
    "date: 2026-03-17",
    `period: ${escapeYaml("Mar '26")}`,
    'author: "Softmax"',
    `listDate: ${escapeYaml("Mar 2026")}`,
    "---",
    "",
    "Imported from the Softmax [media page](/media).",
    "",
    "Imported talk transcripts:",
    "",
    ...sortedVideos.flatMap((video) => [
      `- [${escapeMdxInline(getTalkTitle(video))}](/recyclopedia/${getTalkSlug(video)})`,
      `  from ${escapeMdxInline(video.source)} on ${escapeMdxInline(video.date)}.`,
      "",
    ]),
  ];

  return `${body.join("\n").trim()}\n`;
}

async function writeNote(
  videoId: string,
  forceOverwrite: boolean,
  forceRefresh: boolean,
): Promise<string> {
  const video = videos.find((entry) => entry.youtubeId === videoId);
  if (!video) {
    throw new Error(`No media entry found for video id ${videoId}`);
  }

  const slug = getTalkSlug(video);
  const notePath = path.join(NOTES_DIR, `${slug}.mdx`);
  if (!forceOverwrite && fsSync.existsSync(notePath)) {
    throw new Error(
      `Refusing to overwrite existing note ${notePath}. Re-run with --force.`,
    );
  }

  const transcript = await getTranscript(video, forceRefresh);
  const speakerMappings = await getSpeakerMappings(video);
  const content = buildNoteContent(video, transcript, speakerMappings);
  await fs.writeFile(notePath, content, "utf8");
  return notePath;
}

async function writeTalksIndex(targetIds: string[]): Promise<string> {
  const selectedVideos = videos.filter((video) =>
    targetIds.includes(video.youtubeId),
  );
  const talksIndexPath = path.join(NOTES_DIR, `${getTalksIndexSlug()}.mdx`);
  const content = buildTalksIndexContent(selectedVideos);
  await fs.writeFile(talksIndexPath, content, "utf8");
  return talksIndexPath;
}

async function main() {
  await fs.mkdir(CACHE_ROOT, { recursive: true });

  const args = new Set(process.argv.slice(2));
  const forceOverwrite = args.has("--force");
  const forceRefresh = args.has("--refresh-cache");
  const all = args.has("--all");
  const skipIndex = args.has("--skip-index");
  const requestedVideoId = process.argv
    .slice(2)
    .find((arg) => !arg.startsWith("--"));

  const targetIds = all
    ? videos.map((video) => video.youtubeId)
    : [requestedVideoId ?? videos[0].youtubeId];

  for (const videoId of targetIds) {
    const notePath = await writeNote(videoId, forceOverwrite, forceRefresh);
    console.log(`Wrote ${notePath}`);
  }

  if (!skipIndex) {
    const talksIndexPath = await writeTalksIndex(targetIds);
    console.log(`Wrote ${talksIndexPath}`);
  }
}

void main().catch((error: unknown) => {
  const message = error instanceof Error ? error.message : String(error);
  console.error(message);
  process.exit(1);
});
