export type FeedbackActor = {
  id: string;
  name: string | null;
  email: string | null;
};

export type FeedbackSessionSummary = {
  id: string;
  name: string;
  createdBy: FeedbackActor;
  people: FeedbackSessionPersonSummary[];
  createdAt: string;
  updatedAt: string;
  archivedAt: string | null;
  lastActiveRoute: string | null;
  pages: FeedbackSessionPageSummary[];
  forkedFromId: string | null;
  forkedFromName: string | null;
  commentCount: number;
  textCommentCount: number;
  textEditCount: number;
  entryCount: number;
  canManage: boolean;
  canDelete: boolean;
};

export type FeedbackSessionDetail = FeedbackSessionSummary;

export type FeedbackSessionPersonSummary = {
  actor: FeedbackActor;
  markCount: number;
};

export type FeedbackSessionPageSummary = {
  pageRoute: string;
  entryCount: number;
  updatedAt: string;
};

export type FeedbackCommentRecord = {
  id: string;
  sessionId: string;
  author: FeedbackActor;
  pageRoute: string;
  pageUrl: string;
  selector: string;
  targetText: string | null;
  rectX: number;
  rectY: number;
  rectWidth: number;
  rectHeight: number;
  viewportWidth: number;
  viewportHeight: number;
  body: string;
  createdAt: string;
  updatedAt: string;
};

export type FeedbackTextEditRecord = {
  id: string;
  sessionId: string;
  author: FeedbackActor;
  pageRoute: string;
  pageUrl: string;
  selector: string;
  targetText: string | null;
  rectX: number;
  rectY: number;
  rectWidth: number;
  rectHeight: number;
  viewportWidth: number;
  viewportHeight: number;
  beforeText: string;
  afterText: string;
  createdAt: string;
};

export type FeedbackTextCommentRecord = {
  id: string;
  sessionId: string;
  author: FeedbackActor;
  pageRoute: string;
  pageUrl: string;
  anchorSelector: string;
  selectedText: string;
  quotePrefix: string;
  quoteSuffix: string;
  startOffset: number;
  endOffset: number;
  rectX: number;
  rectY: number;
  rectWidth: number;
  rectHeight: number;
  viewportWidth: number;
  viewportHeight: number;
  body: string;
  createdAt: string;
  updatedAt: string;
};

export type FeedbackPageData = {
  session: FeedbackSessionDetail;
  comments: FeedbackCommentRecord[];
  textComments: FeedbackTextCommentRecord[];
  textEdits: FeedbackTextEditRecord[];
};

export type FeedbackSessionExportData = {
  session: FeedbackSessionDetail;
  comments: FeedbackCommentRecord[];
  textComments: FeedbackTextCommentRecord[];
  textEdits: FeedbackTextEditRecord[];
};

export type FeedbackViewerStatus = {
  isAuthenticated: boolean;
  isSoftmaxTeamMember: boolean;
  user: FeedbackActor | null;
};
