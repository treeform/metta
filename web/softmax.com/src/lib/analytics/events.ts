export const ANALYTICS_EVENTS = {
  apiAccountCreated: "api_account_created",
  apiAccountProfileUpdated: "api_account_profile_updated",
  apiAccountSignedIn: "api_account_signed_in",
  apiCliLoginTokenIssued: "api_cli_login_token_issued",
  accountPageLinkDiscordAccountClicked:
    "account_page_link_discord_account_clicked",
  accountPageSignInWithGithubClicked:
    "account_page_sign_in_with_github_clicked",
  accountPageObservatoryOpenClicked: "account_page_observatory_open_clicked",
  accountPageSignOutClicked: "account_page_sign_out_clicked",
  cliLoginPageAuthCommandCopied: "cli_login_page_auth_command_copied",
  cliLoginPageTokenCopied: "cli_login_page_token_copied",
  footerContactEmailClicked: "footer_contact_email_clicked",
  footerDiscordClicked: "footer_discord_clicked",
  footerGithubClicked: "footer_github_clicked",
  footerPrivacyClicked: "footer_privacy_clicked",
  footerTermsClicked: "footer_terms_clicked",
  footerTwitterClicked: "footer_twitter_clicked",
  homepageBoydAreaClicked: "homepage_boyd_area_clicked",
  homepageBoydAreaDwelled: "homepage_boyd_area_dwelled",
  homepageDashboardLinkClicked: "homepage_dashboard_link_clicked",
  homepageCogamesReadmeClicked: "homepage_cogames_readme_clicked",
  homepageCogamesRepoClicked: "homepage_cogames_repo_clicked",
  jobsPageApplyClicked: "jobs_page_apply_clicked",
  observatoryNavbarActAsExternalClicked:
    "observatory_navbar_act_as_external_clicked",
  observatoryNavbarActAsSoftmaxClicked:
    "observatory_navbar_act_as_softmax_clicked",
  observatoryNavbarSignOutClicked: "observatory_navbar_sign_out_clicked",
} as const;

export type AnalyticsEventName =
  (typeof ANALYTICS_EVENTS)[keyof typeof ANALYTICS_EVENTS];
