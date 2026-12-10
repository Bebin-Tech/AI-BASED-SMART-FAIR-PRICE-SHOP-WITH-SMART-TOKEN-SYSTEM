const config = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID,
}

export const phoneEnabled = Object.values(config).every(Boolean)
let phoneClient

async function initPhoneClient() {
  const [{ initializeApp }, sdk] = await Promise.all([import('@firebase/app'), import('@firebase/auth')])
  const app = initializeApp(config, 'fps-phone')
  const auth = sdk.initializeAuth(app, { persistence: sdk.inMemoryPersistence })
  return { sdk, auth }
}

export async function sendCode(button, phone, language) {
  phoneClient ??= initPhoneClient().catch(error => {
    phoneClient = undefined
    throw error
  })
  const { sdk, auth } = await phoneClient
  auth.languageCode = language
  const verifier = new sdk.RecaptchaVerifier(auth, button, { size: 'invisible' })
  try {
    const confirmation = await sdk.signInWithPhoneNumber(auth, phone, verifier)
    return async code => {
      const { user } = await confirmation.confirm(code)
      try {
        return await user.getIdToken()
      } finally {
        await sdk.signOut(auth)
      }
    }
  } finally {
    verifier.clear()
  }
}
