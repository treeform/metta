import { NextRequest, NextResponse } from "next/server";

import { fetchObservatoryWhoAmI, loadUserByMachineToken } from "@/lib/user";

const NO_STORE_HEADERS = {
  "Cache-Control": "no-store, max-age=0",
};

function getAuthToken(request: NextRequest): string | null {
  return (
    // TODO(old machine-token path): remove X-Auth-Token support once callers migrate
    request.headers.get("X-Auth-Token") ||
    request.headers.get("Authorization")?.replace(/^bearer /i, "") ||
    null
  );
}

export async function GET(request: NextRequest) {
  const authToken = getAuthToken(request);
  if (!authToken) {
    return NextResponse.json(
      { error: "No token provided" },
      { status: 401, headers: NO_STORE_HEADERS },
    );
  }

  // TODO(old machine-token path): remove this block once all callers use Observatory credentials
  const machineTokenUser = await loadUserByMachineToken(authToken);
  if (machineTokenUser) {
    return NextResponse.json(
      {
        user_email: machineTokenUser.email ?? "unknown",
        is_softmax_team_member: machineTokenUser.isSoftmaxTeamMember,
        is_softmax_admin: false,
        subject_type: "user",
        subject_id: machineTokenUser.id,
        owner_user_id: machineTokenUser.id,
        scopes: [],
      },
      { headers: NO_STORE_HEADERS },
    );
  }

  const observatoryWhoAmI = await fetchObservatoryWhoAmI(authToken);
  if (observatoryWhoAmI) {
    return NextResponse.json(observatoryWhoAmI, { headers: NO_STORE_HEADERS });
  }

  return NextResponse.json(
    { error: "Invalid or expired token" },
    { status: 401, headers: NO_STORE_HEADERS },
  );
}
