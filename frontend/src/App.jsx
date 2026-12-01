import { useState } from "react";
import FarmerChat from "./FarmerChat.jsx";
import ReviewConsole from "./ReviewConsole.jsx";

export default function App() {
  const [view, setView] = useState("farmer");
  return (
    <div className="app">
      <header className="top">
        <h1>Agronomist Chat Assist</h1>
        <nav aria-label="Switch view">
          <button className={view === "farmer" ? "tab active" : "tab"} onClick={() => setView("farmer")}>
            Farmer chat
          </button>
          <button className={view === "agronomist" ? "tab active" : "tab"} onClick={() => setView("agronomist")}>
            Agronomist console
          </button>
        </nav>
      </header>
      <main>{view === "farmer" ? <FarmerChat /> : <ReviewConsole />}</main>
      <footer className="foot">
        Prototype. Answers are drafted by AI and checked by an agronomist before you see them.
      </footer>
    </div>
  );
}
