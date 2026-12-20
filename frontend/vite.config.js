import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

const backend = process.env.BACKEND_URL ?? 'http://127.0.0.1:5001';
const paths = ['/signup', '/login', '/logout', '/me', '/medverify'];

export default defineConfig({
    plugins: [react()],
    server: { proxy: Object.fromEntries(paths.map((path) => [path, backend])) },
});
