import { redirect } from "next/navigation";

export const metadata = {
  title: "Softmax - Account Settings",
  description: "Manage your profile and account settings.",
};

export default async function AccountPage() {
  redirect("/observatory/account");
}
