import { redirect } from "next/navigation";

/** Home redirects to the dashboard shell. */
export default function Home() {
  redirect("/dashboard");
}
