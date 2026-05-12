import crypto from "crypto";

import { NextRequest, NextResponse } from "next/server";

import { prisma } from "@/lib/db/prisma";
import {
  allowLocalDashboardSessionForRequest,
  getLocalDashboardUserSeed,
  LOCAL_DASHBOARD_SESSION_TTL_MS,
} from "@/lib/localDashboardSession";
import { CURRENT_TOS_VERSION } from "@/lib/tos";

import { resolveRedirectUrl } from "../../../(main)/sign-in/redirectUrl";

export async function POST(request: NextRequest) {
  if (!allowLocalDashboardSessionForRequest(request)) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  const formData = await request.formData();
  const redirectUrl = resolveRedirectUrl(
    formData.get("redirect_url")?.toString(),
  );
  const { id, email, name } = getLocalDashboardUserSeed();
  const now = new Date();
  const expires = new Date(now.getTime() + LOCAL_DASHBOARD_SESSION_TTL_MS);
  const userData = {
    email,
    name,
    profileCompleted: true,
    tosAcceptedAt: now,
    tosVersion: CURRENT_TOS_VERSION,
  };

  await prisma.user.upsert({
    where: { id },
    update: userData,
    create: { id, ...userData },
  });

  const sessionToken = crypto.randomUUID();
  await prisma.session.create({
    data: {
      sessionToken,
      userId: id,
      expires,
    },
  });

  const response = NextResponse.redirect(new URL(redirectUrl, request.url), {
    status: 303,
  });
  const secureCookie = request.nextUrl.protocol === "https:";
  response.cookies.set(
    `${secureCookie ? "__Secure-" : ""}authjs.session-token`,
    sessionToken,
    {
      httpOnly: true,
      sameSite: "lax",
      secure: secureCookie,
      path: "/",
      expires,
    },
  );
  return response;
}
