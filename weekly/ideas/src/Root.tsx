import React from 'react';
import {Composition} from 'remotion';
import {FPS} from './kit';
import {Beats, calcBeats} from './Beats';
import {Asmr, calcAsmr} from './Asmr';
import {ReadItAgain, calcReadItAgain} from './ReadItAgain';

export const Root: React.FC = () => (
  <>
    <Composition id="Beats" component={Beats} fps={FPS} width={1080} height={1920} durationInFrames={900} defaultProps={{} as any} calculateMetadata={calcBeats} />
    <Composition id="ReadItAgain" component={ReadItAgain} fps={FPS} width={1080} height={1920} durationInFrames={1020} defaultProps={{} as any} calculateMetadata={calcReadItAgain} />
    <Composition id="Asmr" component={Asmr} fps={FPS} width={1080} height={1920} durationInFrames={480} defaultProps={{} as any} calculateMetadata={calcAsmr} />
  </>
);
