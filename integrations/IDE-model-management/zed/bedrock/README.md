# Zed with Ollama and Amazon Bedrock

Zed can offer local Ollama models and Amazon Bedrock models in the same Agent Panel. This setup uses Zed’s native providers and your own AWS account. The template includes Amazon Ergo 1.0 through the US geographic inference profile. The LMA database and IDE sweep continue to handle local model inventory. [Zed gateway guide](https://zed.dev/docs/ai/use-a-gateway#amazon-bedrock) · [Zed local model guide](https://zed.dev/docs/ai/use-a-local-model#ollama)

## 1. Prepare the AWS account

1. Use an AWS account with billing set up and MFA enabled on the root user. Use a dedicated, non-root identity for Zed with temporary credentials. Use an existing AWS CLI v2 named profile for that identity, or assign yourself a dedicated permission set through an organization instance of IAM Identity Center. A standalone IAM Identity Center account instance cannot provide AWS account access through permission sets. If your personal account already uses a non-root console identity and you don’t have a suitable CLI profile, see [short-term API key](#short-term-api-key). [AWS IAM best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html) · [IAM Identity Center account instances](https://docs.aws.amazon.com/singlesignon/latest/userguide/account-instances-identity-center.html)
2. Pick a Bedrock source Region that supports the model and profile. The example uses `us-west-2` with `us.amazon.ergo-1.0`, which AWS currently routes to `us-east-2`. Ergo requires an inference profile. Its US profile can process requests across US Regions. The template leaves global routing disabled. For a different source Region or model, update both templates and check the profile’s current destinations before granting access. A Global profile requires a separate IAM configuration and an explicit `allow_global` opt-in in Zed. [Ergo model card and Regions](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-ergo-1-0.html) · [Global inference permissions](https://docs.aws.amazon.com/bedrock/latest/userguide/global-cross-region-inference.html)
3. Check the model in the Bedrock console’s **Model catalog** in the source Region. In commercial Regions most models are enabled on first use. If a different model requires AWS Marketplace activation or a provider form, complete that as a one-time account setup with an authorized identity. Keep subscription permissions out of Zed’s role. [Bedrock model access](https://docs.aws.amazon.com/bedrock/latest/userguide/model-access.html)
4. Create a monthly cost budget with actual-spend alerts before the first inference request. Bedrock bills usage to your AWS account. Alerts can arrive after charges accrue. [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/) · [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html)

## 2. Grant access to the inference profile

Copy the [IAM policy template](iam-policy.template.json) to the ignored working path and replace both `<ACCOUNT_ID>` placeholders with your AWS account ID. Attach the resulting policy to the dedicated identity used by Zed. For IAM Identity Center, create a custom permission set such as `ZedBedrock`, paste the policy as its inline policy, and assign your user or group that permission set for the target AWS account. The template is for the commercial AWS partition. [AWS permission sets](https://docs.aws.amazon.com/singlesignon/latest/userguide/permissionsetsconcept.html)

```sh
cp -i integrations/IDE-model-management/zed/bedrock/iam-policy.template.json \
  integrations/IDE-model-management/zed/bedrock/iam-policy.json
```

The two inference statements permit `Converse` and `ConverseStream` through the exact Ergo profile. The policy covers the foundation model in the source Region and the destination Region. The profile condition restricts the foundation-model grant to calls through that profile. When adapting the policy, check the destinations using a setup profile allowed to call `bedrock:GetInferenceProfile`. Include every returned destination and the source foundation-model ARN. [AWS geographic inference policy example](https://docs.aws.amazon.com/bedrock/latest/userguide/geographic-cross-region-inference.html) · [Converse API permissions](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html)

```sh
aws bedrock get-inference-profile --profile bedrock-setup --region us-west-2 \
  --inference-profile-identifier us.amazon.ergo-1.0 --query 'models[].modelArn'
```

The third statement optionally allows Zed to discover models and profiles in the source Region. Discovery can show models the identity cannot invoke. You can omit the statement if you only need the explicit model entry. Zed can also show catalog suggestions when discovery permissions are missing. [Zed Bedrock permissions](https://zed.dev/docs/ai/use-a-gateway#amazon-bedrock)

## 3. Connect Zed and keep Ollama available

For a new IAM Identity Center profile, run `aws configure sso --profile zed-bedrock` and select the dedicated permission set. Then sign in. Use the same profile name in AWS CLI and Zed. The SSO Region is where Identity Center is configured. The Bedrock Region is where Zed sends inference requests. [AWS CLI SSO setup](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html)

```sh
aws sso login --profile zed-bedrock
aws sts get-caller-identity --profile zed-bedrock --query Account --output text
```

Run `aws sso login` only for an SSO profile. Compare the printed account number locally to the policy you prepared. STS verifies the identity. The Bedrock check below verifies invocation permissions.

1. Start Ollama and make sure it has a pulled model (`ollama list`). The template uses loopback for Ollama on the Zed machine. If Ollama runs on another machine, keep your existing private endpoint or use a loopback tunnel to it. Avoid exposing an unauthenticated Ollama endpoint to the public internet.
2. Run `zed: open settings file` in Zed. Merge the `language_models.bedrock` and `language_models.ollama` entries from [settings.template.json](settings.template.json) into your user settings. Keep any working Ollama URL, model overrides, and other settings. Replace `profile` with your existing profile name when needed. Zed discovers pulled Ollama models automatically. [Zed Agent settings](https://zed.dev/docs/ai/agent-settings) · [Zed Ollama settings](https://zed.dev/docs/ai/use-a-local-model#ollama)
3. Select an Ollama model in the built-in Agent Panel for everyday work. To use Bedrock, open a new thread and select **Amazon Ergo 1.0 (Bedrock US)**. Starting a new thread avoids sending an earlier local conversation with the cloud request. Review attached files and terminal output before sending. External agents, terminal CLIs, and edit prediction have separate provider settings. [Zed gateway guide](https://zed.dev/docs/ai/use-a-gateway) · [Zed feature-specific settings](https://zed.dev/docs/ai/agent-settings#feature-specific-settings)

The Ergo entry starts with a 65,536-token context setting in Zed and an 8,192-token output limit. These are starter values for the editor. AWS recommends allowing at least 8,192 output tokens because Ergo uses some of them for reasoning. [AWS Ergo setup notes](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-ergo-1-0-coding-tools.html)

### Short-term API key

If you use a non-root console identity, an alternative is to generate a **short-term** key under **Amazon Bedrock → API keys** in the same source Region. The key inherits that identity’s permissions and expires with the console session or after 12 hours, whichever comes first. Set Zed’s `authentication_method` to `api_key`, remove `profile`, then use `agent: open settings` → **LLM Providers → Amazon Bedrock** to enter the key directly into Zed’s keychain-backed form. If the account restricts bearer authentication, use the named profile or have the account owner review the bearer-token policy. [AWS Bedrock API keys](https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys.html) · [Zed Bedrock authentication](https://zed.dev/docs/ai/use-a-gateway#bedrock-authentication)

## 4. Verify and troubleshoot

After account setup, this optional CLI smoke test makes one **billable** non-streaming request using the named profile and a synthetic prompt. It prints the stop reason and usage. Test the keychain path directly in Zed if you chose API key authentication.

```sh
aws bedrock-runtime converse --profile zed-bedrock --region us-west-2 \
  --model-id us.amazon.ergo-1.0 \
  --messages '[{"role":"user","content":[{"text":"Reply with OK."}]}]' \
  --inference-config maxTokens=8192 \
  --query '{stopReason:stopReason,usage:usage}'
```

In an empty test workspace, select each provider in a separate new Zed thread and send `Reply with OK.` Verify that both respond and that Bedrock streams. If you plan to use agent tools, also verify a read-only tool call against a disposable test file. The CLI check does not test streaming or Zed’s tool integration.

| Problem | What to check |
|---|---|
| Missing or expired credentials | Check the selected profile and rerun `aws sso login --profile zed-bedrock` for SSO. For keychain authentication, generate a fresh short-term key in the configured Region. |
| `AccessDeniedException`, or CLI works but Zed fails | Check both invocation actions, the profile ARN with the correct account and source Region, and the foundation-model ARNs in every routing Region. Check any boundaries or organization policies that deny access. CLI `Converse` alone can succeed while Zed streaming is denied. |
| Model missing or `ValidationException` | Check the exact profile ID, source Region, model access, and model’s tool/streaming support. Use `us.amazon.ergo-1.0` for this template and retain its output allowance for reasoning. |
| `ThrottlingException` | Check the source Region’s Bedrock service quotas, reduce concurrent requests, and retry with backoff. |
| Local model missing | Check that Ollama is running and the Zed API URL points to the host with the pulled model. |

## Keep credentials and project data private

- Keep AWS profiles and caches in the standard AWS user configuration outside the checkout. Keep bearer keys in Zed’s keychain. Never place credential values in `settings.json`, `.zed/settings.json`, `.env`, examples, logs, screenshots, or issue reports. If you save an edited settings reference in this repo, use the ignored `zed/settings.json` path. Keep the account-specific IAM policy in the ignored `bedrock/iam-policy.json` path.
- Bedrock can receive prompts, conversation history, files, and tool output that Zed includes in requests. Review model-specific data handling and account invocation logging before sending sensitive code. Leave payload logging off unless you intend to store prompts and responses in CloudWatch Logs or S3. [Bedrock invocation logging](https://docs.aws.amazon.com/bedrock/latest/userguide/model-invocation-logging.html) · [Zed AI privacy](https://zed.dev/docs/ai/privacy-and-security)
- If your account requires a guardrail, configure its identifier and published version in Zed and check the permissions required by your policy. In the Agent Panel, review tool permissions before allowing writes or terminal commands. [Zed Bedrock guardrails](https://zed.dev/docs/ai/use-a-gateway#bedrock-guardrails) · [Zed tool permissions](https://zed.dev/docs/ai/tool-permissions)
