import { redirect } from "next/navigation";
import { HOME_PATH } from "@/lib/session-routing";

export default function HomePage() {
  redirect(HOME_PATH);
}
