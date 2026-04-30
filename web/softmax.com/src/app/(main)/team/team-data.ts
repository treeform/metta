/**
 * Team page data.
 *
 * Headshots live under public/team/ and are served as /team/<file>.
 */

export type Person = {
  name: string;
  anchorId?: string;
  role: string;
  // Pass a string for a paragraph bio, or an array of strings to render as bullets.
  bio: string | string[];
  headshot?: string;
  linkedin?: string;
  twitter?: string;
  website?: string;
  github?: string;
  scholar?: string;
};

export type Collaborator = {
  name: string;
  href: string;
};

export const TEAM_MEMBER_ANCHOR_IDS = {
  emmettShear: "emmett-shear",
  davidBloomin: "david-bloomin",
  adamGoldstein: "adam-goldstein",
  davidLanger: "david-langer",
  yatharthAgarwal: "yatharth-agarwal",
  malcolmHandley: "malcolm-handley",
  kyleHerndon: "kyle-herndon",
  richardHiggins: "richard-higgins",
  malcolmOcean: "malcolm-ocean",
  subhojeetPramanik: "subhojeet-pramanik",
  sAlexSmith: "s-alex-smith",
  andreVonHouck: "andre-von-houck",
} as const;

// ─── Founders ─────────────────────────────────────────────────────────────────

export const founders: Person[] = [
  {
    name: "Emmett Shear",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.emmettShear,
    role: "CEO & Founder",
    bio: [
      "Partner at YC, founder and CEO of Twitch, and extremely interim CEO at OpenAI",
      "Independent researcher in alignment and agency before cofounding Softmax",
    ],
    headshot: "/team/emmett-shear.jpg",
    linkedin: "https://www.linkedin.com/in/emmettshear/",
    twitter: "https://x.com/eshear",
    github: "https://github.com/eshear",
  },
  {
    name: "David Bloomin",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.davidBloomin,
    role: "Founder",
    bio: [
      "Built large-scale infrastructure at Google, Facebook, and Asana for two decades",
      "Cofounded [Plurality Institute](https://www.plurality.institute) and led research on multi-agent AI frameworks and governance methods",
    ],
    headshot: "/team/david-bloomin.jpg",
    linkedin: "https://www.linkedin.com/in/daveey/",
    twitter: "https://twitter.com/daveey",
    website: "https://daveey.github.io/",
    github: "https://github.com/daveey",
    scholar: "https://scholar.google.com/citations?user=_-CObGMAAAAJ",
  },
];

// ─── Board ────────────────────────────────────────────────────────────────────

export const board: Person[] = [
  {
    name: "Adam Goldstein",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.adamGoldstein,
    role: "Board Member and Founder Emeritus",
    bio: [
      "Cofounded Hipmunk before joining Michael Levin's lab at Tufts to research cell signaling, bioelectricity, and basal cognition",
      "Cofounded Softmax and brought the organic alignment thesis into the company's multi-agent research",
    ],
    headshot: "/team/adam-goldstein.jpg",
    linkedin: "https://www.linkedin.com/in/adam-goldstein-510bbb22/",
    twitter: "https://x.com/adamjgoldstein",
    website: "https://www.adamjuliangoldstein.com/",
    github: "https://github.com/adamjuliangoldstein",
  },
  {
    name: "David Langer",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.davidLanger,
    role: "Board Member",
    bio: [
      "Founder and Managing Partner at Lionheart Ventures, backing AI, mental health, and climate companies",
      "Previously founded Zesty (YC-backed, acquired by Square in 2018) and GroupSpaces",
    ],
    headshot: "/team/david-langer.jpg",
    linkedin: "https://www.linkedin.com/in/davidlanger/",
    twitter: "https://x.com/langer",
    website: "https://www.lionheart.vc/",
  },
];

// ─── Team ─────────────────────────────────────────────────────────────────────
// Alphabetical by last name.

export const team: Person[] = [
  {
    name: "Yatharth Agarwal",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.yatharthAgarwal,
    role: "Cofounder Stanford AI Group · Screentime addiction researcher",
    bio: [
      "Created first high-school curriculum and for-credit Stanford class on AI safety; co-taught AI ethics course attended by Duke/NYU faculty; led AI regulation seminar at Stanford Law with CA Supreme Court justice",
      "Previously led AI at Axle Health; researched [screentime addiction](https://screentime.stanford.edu); and written extensively on self-alignment in humans",
    ],
    headshot: "/team/yatharth-agarwal.jpg",
    linkedin: "https://www.linkedin.com/in/yatharthagarwal/",
    twitter: "https://twitter.com/AskYatharth",
    github: "https://github.com/yatharth",
  },
  {
    name: "Malcolm Handley",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.malcolmHandley,
    role: "Ex-Asana #1 · Founder, nuclear fusion VC",
    bio: [
      "First employee at Asana, early engineer at Google",
      "Founded Strong Atomics, a nuclear fusion VC; advisor at ARPA-E",
    ],
    // TODO: photo is low-res from Stellar Energy Foundation.
    headshot: "/team/malcolm-handley.jpg",
    linkedin: "https://www.linkedin.com/in/malcolm-handley-a3b8211/",
    twitter: "https://x.com/malcolmredheron",
  },
  {
    name: "Kyle Herndon",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.kyleHerndon,
    role: "ML compilers · IREE, torch-mlir",
    bio: [
      "Software engineer specialising in ML compilers and high-performance systems, with contributions across [IREE](https://iree.dev), [torch-mlir](https://github.com/llvm/torch-mlir), and the ROCm ecosystem",
      "Works on performance engineering and the multi-agent reinforcement learning training stack",
    ],
    headshot: "/team/kyle-herndon.jpg",
    linkedin: "https://www.linkedin.com/in/kylewherndon/",
    website: "http://www.kyleherndon.com/",
    github: "https://github.com/KyleHerndon",
  },
  {
    name: "Richard Higgins",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.richardHiggins,
    role: "PhD Michigan · CVPR, ICCV, NeurIPS",
    bio: [
      "PhD at Michigan, with research spanning compositional image editing with latent diffusion ([ICCV 2025](https://openaccess.thecvf.com/content/ICCV2025W/S3DSGR/html/Higgins_SELDOM_Scene_Editing_via_Latent_Diffusion_with_Object-centric_Modifications_ICCVW_2025_paper.html)), hand-object segmentation in video ([CVPR 2023](https://openaccess.thecvf.com/content/CVPR2023/papers/Higgins_MOVES_Manipulated_Objects_in_Video_Enable_Segmentation_CVPR_2023_paper.pdf), [NeurIPS 2021](https://proceedings.neurips.cc/paper/2021/hash/2e976ab88a42d723d9f2ee6027b707f5-Abstract.html)), and solar magnetic field estimation",
      "Previously visiting academic at NYU Courant and CV research intern at Meta",
    ],
    headshot: "/team/richard-higgins.jpg",
    linkedin: "https://www.linkedin.com/in/relh/",
    website: "http://www.relh.net/",
    github: "https://github.com/relh",
  },
  {
    name: "Malcolm Ocean",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.malcolmOcean,
    role: "Writer · Creator of Intend.do",
    bio: [
      "Writer, software designer, and researcher focused on collective intelligence, rationality, and the mechanics of trust between agents",
      "Created [Intend.do](https://intend.do), a goal-pursuit app rooted in his writing on meta-cognition, and has spent over a decade publishing influential essays on mutualism, cultural evolution, and how groups think together",
    ],
    headshot: "/team/malcolm-ocean.jpg",
    linkedin: "https://www.linkedin.com/in/malcolmocean/",
    twitter: "https://twitter.com/malcolm_ocean",
    website: "https://malcolmocean.com/",
    github: "https://github.com/malcolmocean",
  },
  {
    name: "Subhojeet Pramanik",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.subhojeetPramanik,
    role: "Alberta RLAI · ex-IBM Research",
    bio: [
      "MSc at Alberta's RLAI lab; AI researcher in reinforcement learning and representation learning; introduced the Recurrent Linear Transformer ([AGaLiTe, TMLR 2024](https://arxiv.org/abs/2310.15719))",
      "Previously at IBM Research and author of OmniNet, a unified architecture for multi-modal multi-task learning",
    ],
    headshot: "/team/subhojeet-pramanik.jpg",
    linkedin: "https://www.linkedin.com/in/subho406/",
    website: "https://www.subho.in/",
    github: "https://github.com/subho406",
    scholar: "https://scholar.google.com/citations?user=qi8GdxIAAAAJ&hl=en",
  },
  {
    name: "S. Alex Smith",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.sAlexSmith,
    role: "PhD UCLA · Led infra at Asana",
    bio: [
      "Math at Cornell, then math PhD at UCLA",
      "Led the infrastructure organization at Asana with deep experience in large-scale backend and storage systems",
    ],
    headshot: "/team/alex-smith.jpg",
    linkedin: "https://www.linkedin.com/in/s-alex-smith-4194886/",
    github: "https://github.com/sasmith",
  },
  {
    name: "André von Houck",
    anchorId: TEAM_MEMBER_ANCHOR_IDS.andreVonHouck,
    role: "Creator of pixie, boxy, chroma",
    bio: [
      "Prolific contributor to the Nim programming language community, where he has authored many widely used open-source libraries — [pixie](https://github.com/treeform/pixie) (2D graphics), [boxy](https://github.com/treeform/boxy) (GPU rendering), [jsony](https://github.com/treeform/jsony), [chroma](https://github.com/treeform/chroma), and [40+ others](https://github.com/treeform/hobby)",
      "Works on the game engine and game UX",
    ],
    headshot: "/team/andre-von-houck.jpg",
    github: "https://github.com/treeform",
  },
];

// ─── Research Collaborators ───────────────────────────────────────────────────
// Currently hidden on the page; uncomment the JSX in page.tsx when re-enabling.

export const collaborators: Collaborator[] = [
  {
    name: "Michael Levin",
    href: "https://as.tufts.edu/biology/people/faculty/michael-levin",
  },
  { name: "Ken Wilber", href: "https://kenwilber.com/" },
  { name: "Chris Fields", href: "https://chrisfieldsresearch.com/" },
  { name: "Ken Stanley", href: "https://www.kenstanley.net/" },
  { name: "Denis Noble", href: "https://www.denisnoble.com/" },
  { name: "Andrew Briggs", href: "https://andrewbriggs.org/" },
  { name: "Jeff Clune", href: "http://jeffclune.com/" },
  { name: "Erik Hoel", href: "https://substack.com/@erikhoel" },
  {
    name: "Ryan Smith",
    href: "https://www.laureateinstitute.org/ryan-smith.html",
  },
  {
    name: "Center for the Study of Apparent Selves",
    href: "https://apparentselves.org/",
  },
  { name: "Dalton Sakthivadivel", href: "https://darsakthi.github.io/" },
  { name: "Perry Marshall", href: "https://perrymarshall.info/evolution-2-0/" },
];

export const allPeople: Person[] = [...founders, ...board, ...team];

export function getPersonAnchorId(person: Person): string {
  if (!person.anchorId) {
    throw new Error(`Missing anchorId for team member: ${person.name}`);
  }
  return person.anchorId;
}

export function getTeamMemberHref(name: string): string | null {
  const person = allPeople.find((candidate) => candidate.name === name);
  if (!person) {
    return null;
  }
  return `/team#${getPersonAnchorId(person)}`;
}
