import type { Preview } from "@storybook/react-vite";

import "../src/index.css";

export default {
  parameters: { a11y: { test: "error" }, layout: "padded" },
} satisfies Preview;
