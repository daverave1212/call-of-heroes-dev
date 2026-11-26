import { Link } from "react-router-dom";
import Page from "../../../containers/Page/Page";
import { QGTitle1 } from "../../Tools/TitleGenerator";

import './LearnOverview.css'
import { useConstIsPortrait } from "../../../utils";

export function LearnOverview() {

    const isPortrait = useConstIsPortrait()

    return <div className="page padding-2 home-font">
        <div className="center-content padding-3 gap-2">
            <QGTitle1 text={"Learn to Play"} height={60}/>
            <p className="darker-gray" style={{fontSize: '1.25em'}}>Four ways to get into QuestGuard. Choose where to begin.</p>
        </div>
        <div className={isPortrait? "flex column gap-1": "grid-2 grid-gap-1"}>
            <LearnCard title="Quick Start Guide" src="/Icons/UI/Dashboard/video.png" href="" isDisabled={true}>
                <span className="gray">Coming soon!</span>
                {/* Watch our YouTube guide to quickly learn how to play QuestGuard. */}
            </LearnCard>
            <LearnCard title="Transition Guide" src="/Icons/UI/Dashboard/d20.png" href="/Learn/TransitionGuide">
                Coming from D&D, Pathfinder, or Daggerheart? Read this guide to see what's different!
            </LearnCard>
            <LearnCard title="Rules Glossary" src="/Icons/UI/Dashboard/book.png" href="/Other/Rules">
                Look up rules, terms, and key concepts.
            </LearnCard>
            <LearnCard title="New Player Guide" src="/Icons/UI/Dashboard/map2.png" href="" isDisabled={true}>
                <span className="gray">Coming soon!</span>
                {/* New to the hobby? We got you covered! Click here to learn all about tabletop RPG's. */}
            </LearnCard>
        </div>
    </div>

}

function LearnCard({src, title, href, isDisabled, children}) {

    const isPortrait = useConstIsPortrait()

    return <Link className="learn-card flex row rounded learn-card-hover-animation" to={href}>
        <div className="learn-card-img-box center-content">
            <div className="width-100 padding-1 rounded" style={{backgroundColor: 'var(--theme-color-lightest)'}}>
                <img src={src} className="purple-icon width-100"/>
            </div>
        </div>
        <div style={{width: '1px', backgroundColor: 'lightgray'}}/>
        <div className="center-content gap-1 flex-grow">
            <h3 className="left-text theme-color-darker" style={{fontSize: '1.5em'}}>{title}</h3>
            <p className="left-text" style={{fontSize: '1.25em'}}>{children}</p>
        </div>
    </Link>
}