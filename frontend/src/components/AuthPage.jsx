
import React, { useState } from 'react'
import { api } from '../api/client'
import './AuthPage.css'

export default function AuthPage({ onAuthenticated }) {
  const [mode, setMode] = useState('login')
  const [otpStep, setOtpStep] = useState(false)

  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [otp, setOtp] = useState('')

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setSuccess('')

    if (otpStep && !/^\d{6}$/.test(otp)) {
      setError('Please enter a valid 6-digit OTP.')
      return
    }

    if (mode === 'register' && password !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    setLoading(true)

    try {
      if (otpStep) {
        const result = await api.verifyOwnerOtp({
          email,
          otp,
        })

        await onAuthenticated(result.access_token)
      } else if (mode === 'register') {
        await api.register({
          name,
          email,
          phone,
          password,
        })

        setSuccess('Account created successfully. Please log in.')
        setMode('login')
        setPassword('')
        setConfirmPassword('')
      } else {
        const result = await api.login({
          email,
          password,
        })

        if (result.requires_otp) {
          setOtpStep(true)
          setOtp('')
          setSuccess('A verification code has been sent to your email. It is valid for 5 minutes.')
        } else {
          await onAuthenticated(result.access_token)
        }
      }
    } catch (err) {
      setError(err.message || 'Something went wrong.')
    } finally {
      setLoading(false)
    }
  }

  const switchMode = (nextMode) => {
    setMode(nextMode)
    setOtpStep(false)
    setOtp('')
    setPassword('')
    setConfirmPassword('')
    setError('')
    setSuccess('')
  }

  const returnToLogin = () => {
    setOtpStep(false)
    setOtp('')
    setPassword('')
    setError('')
    setSuccess('')
  }

  return (
    <main className="auth-page">
      <section className="auth-card">
        <div className="auth-brand">
          <h1>Bon Apetite</h1>
          <p>For the Hands That Create, and the Hearts They Serve.</p>
        </div>

        <div className="auth-heading">
          <h2>
            {otpStep
              ? 'Verify Your Identity'
              : mode === 'login'
                ? 'Welcome Back'
                : 'Create Your Account'}
          </h2>

          <p>
            {otpStep
              ? 'Enter the 6-digit verification code sent to your registered email.'
              : mode === 'login'
                ? 'Sign in to continue to Bon Apetite.'
                : 'Join Bon Apetite and start planning your events.'}
          </p>
        </div>

        {error && <div className="auth-message error">{error}</div>}
        {success && <div className="auth-message success">{success}</div>}

        <form className="auth-form" onSubmit={handleSubmit}>
          {otpStep ? (
            <>
              <label htmlFor="auth-otp">Verification Code</label>

              <input
                id="auth-otp"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                value={otp}
                onChange={(e) =>
                  setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))
                }
                placeholder="Enter 6-digit OTP"
                maxLength={6}
                pattern="[0-9]{6}"
                required
                autoFocus
              />

              <button
                type="submit"
                className="auth-submit"
                disabled={loading || otp.length !== 6}
              >
                {loading ? 'Verifying...' : 'Verify & Sign In'}
              </button>

              <button
                type="button"
                className="auth-back"
                onClick={returnToLogin}
                disabled={loading}
              >
                Back to Login
              </button>
            </>
          ) : (
            <>
              {mode === 'register' && (
                <>
                  <label htmlFor="auth-name">Full Name</label>
                  <input
                    id="auth-name"
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Enter your full name"
                    required
                    maxLength={100}
                  />

                  <label htmlFor="auth-phone">Phone Number</label>
                  <input
                    id="auth-phone"
                    type="tel"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="10-digit phone number"
                    pattern="[0-9]{10}"
                    maxLength={10}
                    required
                  />
                </>
              )}

              <label htmlFor="auth-email">Email Address</label>
              <input
                id="auth-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Enter your email"
                required
              />

              <label htmlFor="auth-password">Password</label>
              <input
                id="auth-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                minLength={8}
                maxLength={128}
                required
              />

              {mode === 'register' && (
                <>
                  <label htmlFor="auth-confirm-password">
                    Confirm Password
                  </label>

                  <input
                    id="auth-confirm-password"
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter your password"
                    minLength={8}
                    maxLength={128}
                    required
                  />
                </>
              )}

              <button
                type="submit"
                className="auth-submit"
                disabled={loading}
              >
                {loading
                  ? 'Please wait...'
                  : mode === 'login'
                    ? 'Sign In'
                    : 'Create Account'}
              </button>
            </>
          )}
        </form>

        {!otpStep && (
          <div className="auth-switch">
            {mode === 'login' ? (
              <>
                Don't have an account?{' '}
                <button
                  type="button"
                  onClick={() => switchMode('register')}
                >
                  Register
                </button>
              </>
            ) : (
              <>
                Already have an account?{' '}
                <button
                  type="button"
                  onClick={() => switchMode('login')}
                >
                  Sign In
                </button>
              </>
            )}
          </div>
        )}
      </section>
    </main>
  )
}
