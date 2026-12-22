import { defineConfig } from "vite";

export default defineConfig({
  build: {
    outDir: "dist",
    emptyOutDir: false,
    lib: {
      entry: "src/web-component/proxyguard-upload.ts",
      name: "AttendanceGuardUpload",
      formats: ["iife"],
      fileName: () => "attendanceguard-upload.js",
    },
  },
});
