import { NextRequest, NextResponse } from "next/server";

import {
  loadUserByMachineToken,
  loadUserByObservatoryCredential,
  UserInfo,
} from "@/lib/user";

type Response =
  | {
      valid: true;
      user: UserInfo;
    }
  | { valid: false; error: string };

function typedResponse(
  response: Response,
  status: number = 200,
): NextResponse<Response> {
  return NextResponse.json(response, { status });
}

export async function GET(request: NextRequest) {
  console.warn(
    `DEPRECATED: /api/validate called (User-Agent: ${request.headers.get("User-Agent") ?? "unknown"})`,
  );

  try {
    // TODO(old machine-token path): remove X-Auth-Token support once callers migrate
    const authToken =
      request.headers.get("X-Auth-Token") ||
      request.headers.get("Authorization")?.replace(/^bearer /i, "");

    if (!authToken) {
      return typedResponse({ valid: false, error: "No token provided" }, 401);
    }

    // TODO(old machine-token path): remove loadUserByMachineToken once all callers use Observatory credentials
    const user =
      (await loadUserByMachineToken(authToken)) ||
      (await loadUserByObservatoryCredential(authToken, {
        fromValidateRoute: true,
      }));
    if (user) {
      return typedResponse({
        valid: true,
        user,
      });
    }

    // If token validation failed, return 401
    return typedResponse(
      { valid: false, error: "Invalid or expired token" },
      401,
    );
  } catch (error) {
    console.error("Session validation error:", error);
    return typedResponse({ valid: false, error: "Validation failed" }, 500);
  }
}
