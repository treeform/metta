-- CreateTable
CREATE TABLE "FeedbackSession" (
    "id" TEXT NOT NULL,
    "name" TEXT NOT NULL,
    "createdById" TEXT NOT NULL,
    "forkedFromId" TEXT,
    "lastActiveRoute" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,
    "archivedAt" TIMESTAMP(3),

    CONSTRAINT "FeedbackSession_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "FeedbackComment" (
    "id" TEXT NOT NULL,
    "sessionId" TEXT NOT NULL,
    "authorId" TEXT NOT NULL,
    "pageRoute" TEXT NOT NULL,
    "pageUrl" TEXT NOT NULL,
    "selector" TEXT NOT NULL,
    "targetText" TEXT,
    "rectX" INTEGER NOT NULL,
    "rectY" INTEGER NOT NULL,
    "rectWidth" INTEGER NOT NULL,
    "rectHeight" INTEGER NOT NULL,
    "viewportWidth" INTEGER NOT NULL,
    "viewportHeight" INTEGER NOT NULL,
    "body" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "FeedbackComment_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "FeedbackTextEdit" (
    "id" TEXT NOT NULL,
    "sessionId" TEXT NOT NULL,
    "authorId" TEXT NOT NULL,
    "pageRoute" TEXT NOT NULL,
    "pageUrl" TEXT NOT NULL,
    "selector" TEXT NOT NULL,
    "targetText" TEXT,
    "rectX" INTEGER NOT NULL,
    "rectY" INTEGER NOT NULL,
    "rectWidth" INTEGER NOT NULL,
    "rectHeight" INTEGER NOT NULL,
    "viewportWidth" INTEGER NOT NULL,
    "viewportHeight" INTEGER NOT NULL,
    "beforeText" TEXT NOT NULL,
    "afterText" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "FeedbackTextEdit_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "FeedbackTextComment" (
    "id" TEXT NOT NULL,
    "sessionId" TEXT NOT NULL,
    "authorId" TEXT NOT NULL,
    "pageRoute" TEXT NOT NULL,
    "pageUrl" TEXT NOT NULL,
    "anchorSelector" TEXT NOT NULL,
    "selectedText" TEXT NOT NULL,
    "quotePrefix" TEXT NOT NULL,
    "quoteSuffix" TEXT NOT NULL,
    "startOffset" INTEGER NOT NULL,
    "endOffset" INTEGER NOT NULL,
    "rectX" INTEGER NOT NULL,
    "rectY" INTEGER NOT NULL,
    "rectWidth" INTEGER NOT NULL,
    "rectHeight" INTEGER NOT NULL,
    "viewportWidth" INTEGER NOT NULL,
    "viewportHeight" INTEGER NOT NULL,
    "body" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "FeedbackTextComment_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE INDEX "FeedbackSession_updatedAt_idx" ON "FeedbackSession"("updatedAt");

-- CreateIndex
CREATE INDEX "FeedbackComment_sessionId_pageRoute_createdAt_idx" ON "FeedbackComment"("sessionId", "pageRoute", "createdAt");

-- CreateIndex
CREATE INDEX "FeedbackTextEdit_sessionId_pageRoute_createdAt_idx" ON "FeedbackTextEdit"("sessionId", "pageRoute", "createdAt");

-- CreateIndex
CREATE INDEX "FeedbackTextComment_sessionId_pageRoute_createdAt_idx" ON "FeedbackTextComment"("sessionId", "pageRoute", "createdAt");

-- AddForeignKey
ALTER TABLE "FeedbackSession" ADD CONSTRAINT "FeedbackSession_createdById_fkey" FOREIGN KEY ("createdById") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "FeedbackSession" ADD CONSTRAINT "FeedbackSession_forkedFromId_fkey" FOREIGN KEY ("forkedFromId") REFERENCES "FeedbackSession"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "FeedbackComment" ADD CONSTRAINT "FeedbackComment_sessionId_fkey" FOREIGN KEY ("sessionId") REFERENCES "FeedbackSession"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "FeedbackComment" ADD CONSTRAINT "FeedbackComment_authorId_fkey" FOREIGN KEY ("authorId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "FeedbackTextEdit" ADD CONSTRAINT "FeedbackTextEdit_sessionId_fkey" FOREIGN KEY ("sessionId") REFERENCES "FeedbackSession"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "FeedbackTextEdit" ADD CONSTRAINT "FeedbackTextEdit_authorId_fkey" FOREIGN KEY ("authorId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "FeedbackTextComment" ADD CONSTRAINT "FeedbackTextComment_sessionId_fkey" FOREIGN KEY ("sessionId") REFERENCES "FeedbackSession"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "FeedbackTextComment" ADD CONSTRAINT "FeedbackTextComment_authorId_fkey" FOREIGN KEY ("authorId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;
