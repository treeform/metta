export function GET(request: Request) {
  return Response.redirect(new URL("/play_amongthem.md", request.url), 307);
}
