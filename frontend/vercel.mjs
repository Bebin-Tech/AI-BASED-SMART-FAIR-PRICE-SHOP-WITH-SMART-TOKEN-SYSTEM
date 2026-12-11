const apiOrigin = process.env.FPS_API_ORIGIN?.trim()

if (!apiOrigin) {
  throw new Error('Set FPS_API_ORIGIN to the hosted FastAPI HTTPS origin before deploying.')
}

const backend = new URL(apiOrigin)
if (backend.protocol !== 'https:' || backend.username || backend.password ||
    backend.pathname !== '/' || backend.search || backend.hash ||
    ['localhost', '127.0.0.1', '[::1]'].includes(backend.hostname)) {
  throw new Error('FPS_API_ORIGIN must be a public HTTPS origin without credentials or a path.')
}

export const config = {
  framework: 'vite',
  outputDirectory: 'dist',
  rewrites: [
    { source: '/api/:path*', destination: `${backend.origin}/api/:path*` },
    { source: '/portal/:path*', destination: '/index.html' },
    { source: '/sign-in/:path*', destination: '/index.html' },
    { source: '/register', destination: '/index.html' },
    { source: '/status', destination: '/index.html' },
  ],
}
