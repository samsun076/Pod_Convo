import { Link, Plus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

/** Home: the heading over the paste box. The box does nothing yet. */
export function Home() {
  return (
    <main className="mx-auto max-w-page px-page-x">
      <section className="pt-hero-top pb-hero-bottom text-center">
        <h1 className="mb-hero-gap font-display text-hero">What are we talking about tonight?</h1>
        <PasteBox />
      </section>
    </main>
  )
}

function PasteBox() {
  return (
    <div className="mx-auto flex h-paste-height max-w-paste items-center gap-paste-gap rounded-pill bg-glass py-paste-pad pr-paste-pad pl-paste-pad-left shadow-paste backdrop-blur-glass backdrop-saturate-140">
      <Link aria-hidden className="size-icon" strokeWidth={1.8} />
      <Input
        aria-label="YouTube link"
        placeholder="Paste a YouTube podcast link"
        className="h-auto flex-1 rounded-none border-0 bg-transparent p-0 text-paste font-medium shadow-none focus-visible:ring-0 md:text-paste dark:bg-transparent"
      />
      <span className="whitespace-nowrap text-hint text-dim">or ⌘V anywhere</span>
      <Button className="h-button-height gap-button-gap rounded-lg px-button-x text-button font-semibold has-[>svg]:px-button-x">
        <Plus aria-hidden className="size-icon-sm" strokeWidth={2.2} />
        Add
      </Button>
    </div>
  )
}
