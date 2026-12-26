import localFont from "next/font/local";
import LoginClient from "./LoginClient";
import "./login.css";
import "./_occasion/occasion.css";
import { existsSync } from "node:fs";
import { OccasionFromTool, OccasionToday } from "@/lib/occasions";

// Display typeface for the sign-in page only (headline, headings, numerals, buttons). Bundled with
// the app (SIL Open Font License, see ./fonts/OFL.txt) so it looks the same on every device and
// never waits on an outside font host.
const SignInDisplayFont = localFont({
  src: "./fonts/Gabarito-Variable.woff2",
  weight: "400 900",
  style: "normal",
  display: "swap",
  variable: "--font-si-display",
});

// One file on the server turns every occasion off at once (see occasion_service.py).
const SwitchedOff = () => existsSync(process.env.OCCASIONS_OFF_FILE || "/home/ubuntu/occasions-off");

type LoginSearchParams = {
  role?: string | string[];
  /** Tools: ?occasion=new-year (or new-year-soon-1, christmas-belated) shows that look on any day, ?occasion=none the usual page. */
  occasion?: string | string[];
};

function GetRoleParam(SearchParams?: LoginSearchParams | null) {
  const RoleValue = SearchParams?.role;
  return Array.isArray(RoleValue) ? RoleValue[0] : RoleValue || null;
}

export default async function LoginPage({
  searchParams,
}: {
  searchParams?: Promise<LoginSearchParams>;
}) {
  const ResolvedSearchParams = searchParams ? await searchParams : null;
  const Asked = ResolvedSearchParams?.occasion;
  const Occasion = typeof Asked === "string" && Asked ? OccasionFromTool(Asked) : SwitchedOff() ? null : OccasionToday();

  return (
    <div className={SignInDisplayFont.variable}>
      <LoginClient InitialRole={GetRoleParam(ResolvedSearchParams)} Occasion={Occasion} />
    </div>
  );
}
