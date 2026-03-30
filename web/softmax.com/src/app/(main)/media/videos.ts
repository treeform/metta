export type MediaVideo = {
  title: string;
  date: string;
  source: string;
  description: string;
  youtubeId: string;
};

export const videos: MediaVideo[] = [
  {
    title: "Scaling Up Organic Alignment",
    date: "July 28, 2025",
    source: "Softmax Introduction",
    description:
      "Technical overview of how Softmax uses multi-agent reinforcement learning to evolve cooperation.",
    youtubeId: "UgKx0jNOnr8",
  },
  {
    title: "Why Nature Holds the Answer to Alignment",
    date: "September 29, 2025",
    source: "Win-Win Podcast",
    description:
      "Exploring how biological systems achieve alignment through collective identities and why we should mimic this in AI.",
    youtubeId: "Nkhp-mb6FRc",
  },
  {
    title: "Building AI That Actually Cares",
    date: "November 17, 2025",
    source: "a16z Podcast",
    description:
      "Emmett challenges the steering-control paradigm and explains why AGI must be treated as a teammate rather than a tool.",
    youtubeId: "Ua8nPJ1_yk8",
  },
  {
    title: "Controlling Tools or Aligning Creatures?",
    date: "December 27, 2025",
    source: "The Cognitive Revolution",
    description:
      "A deep dive into multi-agent simulations, theory of mind, and the moral status of advanced systems.",
    youtubeId: "-4G5zFYT2M8",
  },
  {
    title: "Explaining AI to the Humanities",
    date: "January 31, 2026",
    source: "The Hope Axis",
    description:
      "A philosophical exploration of AI, discussing interiority, art, and why alignment is a shared direction, not a restriction.",
    youtubeId: "5qRgjypTfUs",
  },
];

export function getYoutubeUrl(video: Pick<MediaVideo, "youtubeId">): string {
  return `https://www.youtube.com/watch?v=${video.youtubeId}`;
}
