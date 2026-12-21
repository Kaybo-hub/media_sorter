import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"

// In development, send every API route to the Flask server.
// ("/search" also covers /search-files and /search-videos.)
const FLASK = "http://127.0.0.1:5000"
const API_ROUTES = [
    "/pick-path", "/sort-media", "/find-media", "/job-status", "/cancel-job",
    "/gallery", "/outputs", "/index-folder", "/search", "/media", "/clip-thumb",
]

export default defineConfig({
    plugins: [react()],
    server: { proxy: Object.fromEntries(API_ROUTES.map((route) => [route, FLASK])) },
    test: { environment: "jsdom", globals: true },
})
