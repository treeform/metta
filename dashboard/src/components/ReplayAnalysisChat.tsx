'use client'
import { useEffect, useRef, useState } from 'react'
import { AnalysisRichText } from './AnalysisRichText'
import { readClientAuthToken, type ProfileEpisode, type ProfileOpponentStats } from '../lib/api'

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
}

interface Props {
  systemContext: string
  episodes: ProfileEpisode[]
  opponentStats: Record<string, ProfileOpponentStats>
}

export function ReplayAnalysisChat({ systemContext, episodes, opponentStats }: Props) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const initialized = useRef(false)

  useEffect(() => {
    if (!initialized.current) {
      initialized.current = true
      const initialMsg: Message = {
        id: crypto.randomUUID(),
        role: 'user',
        content: systemContext,
      }
      setMessages([initialMsg])
      sendMessage([initialMsg])
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const sendMessage = async (messageHistory: Message[]) => {
    setIsLoading(true)
    const assistantMsg: Message = {
      id: crypto.randomUUID(),
      role: 'assistant',
      content: '',
    }
    setMessages((prev) => [...prev, assistantMsg])

    try {
      const authToken = readClientAuthToken()
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: authToken
          ? { 'Content-Type': 'application/json', 'X-Auth-Token': authToken }
          : { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages: messageHistory.map((m) => ({ role: m.role, content: m.content })),
        }),
      })

      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      if (!response.body) throw new Error('No response body')

      const reader = response.body.getReader()
      const decoder = new TextDecoder()

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        const chunk = decoder.decode(value)
        assistantMsg.content += chunk
        setMessages((prev) => [...prev.slice(0, -1), { ...assistantMsg }])
      }
    } catch (error) {
      assistantMsg.content = `Error: ${error instanceof Error ? error.message : 'Failed to get response'}`
      setMessages((prev) => [...prev.slice(0, -1), { ...assistantMsg }])
    } finally {
      setIsLoading(false)
    }
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!input.trim() || isLoading) return
    const userMsg: Message = {
      id: crypto.randomUUID(),
      role: 'user',
      content: input,
    }
    const newHistory = [...messages, userMsg]
    setMessages(newHistory)
    setInput('')
    sendMessage(newHistory)
  }

  const scrollRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight
  }, [messages])

  // Add style tag for animations
  useEffect(() => {
    const style = document.createElement('style')
    style.textContent = `
      @keyframes bounce {
        0%, 100% { transform: translateY(0); }
        50% { transform: translateY(-8px); }
      }
      .dot-bounce {
        display: inline-block;
        width: 4px;
        height: 4px;
        border-radius: 50%;
        background: currentColor;
        margin: 0 2px;
        animation: bounce 1.4s infinite;
      }
      .dot-bounce:nth-child(1) { animation-delay: 0s; }
      .dot-bounce:nth-child(2) { animation-delay: 0.2s; }
      .dot-bounce:nth-child(3) { animation-delay: 0.4s; }
    `
    document.head.appendChild(style)
    return () => style.remove()
  }, [])

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        height: '600px',
        background: '#1a1a1a',
        borderRadius: '8px',
        border: '1px solid #333',
        overflow: 'hidden',
      }}
    >
      {/* Messages */}
      <div
        ref={scrollRef}
        style={{ flex: 1, overflowY: 'auto', padding: '16px', display: 'flex', flexDirection: 'column', gap: '12px' }}
      >
        {messages.map((msg, idx) =>
          msg.role === 'assistant' ? (
            <div key={msg.id} style={{ display: 'flex', justifyContent: 'flex-start' }}>
              <div style={{ maxWidth: '85%' }}>
                {msg.content ? (
                  <AnalysisRichText text={msg.content} episodes={episodes} opponentStats={opponentStats} />
                ) : isLoading && idx === messages.length - 1 ? (
                  <div
                    style={{
                      background: '#2d2d2d',
                      border: '1px solid #333',
                      borderRadius: 10,
                      padding: 12,
                      color: '#e0e0e0',
                      display: 'flex',
                      alignItems: 'center',
                      gap: 4,
                    }}
                  >
                    <span style={{ display: 'inline-block', lineHeight: 1 }}>
                      <span className="dot-bounce" />
                      <span className="dot-bounce" />
                      <span className="dot-bounce" />
                    </span>
                  </div>
                ) : null}
              </div>
            </div>
          ) : (
            <div key={msg.id} style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <div
                style={{
                  maxWidth: '80%',
                  padding: '12px 16px',
                  borderRadius: '8px',
                  background: '#0d7bff',
                  color: '#fff',
                  fontSize: '14px',
                  lineHeight: '1.5',
                  wordWrap: 'break-word',
                  whiteSpace: 'pre-wrap',
                }}
              >
                {msg.content}
              </div>
            </div>
          )
        )}
      </div>

      {/* Input */}
      <form
        onSubmit={handleSubmit}
        style={{
          display: 'flex',
          gap: '8px',
          padding: '12px 16px',
          borderTop: '1px solid #333',
          background: '#0f0f0f',
        }}
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a follow-up question…"
          disabled={isLoading}
          style={{
            flex: 1,
            padding: '10px 12px',
            border: '1px solid #444',
            borderRadius: '6px',
            fontSize: '14px',
            fontFamily: 'inherit',
            background: '#2d2d2d',
            color: '#e0e0e0',
          }}
        />
        <button
          type="submit"
          disabled={isLoading || !input.trim()}
          style={{
            padding: '10px 16px',
            background: !isLoading && input.trim() ? '#0d7bff' : '#444',
            color: '#fff',
            border: 'none',
            borderRadius: '6px',
            fontSize: '14px',
            fontWeight: '500',
            cursor: isLoading || !input.trim() ? 'not-allowed' : 'pointer',
            transition: 'background 0.2s',
          }}
        >
          Send
        </button>
      </form>
    </div>
  )
}
