'use client'
import {createContext,useContext,useMemo} from 'react'
import {translateText} from '../utils/pageTranslation'
export const LocaleContext=createContext(null)
export function useTranslation(preferredLanguage) {
 const language=useContext(LocaleContext)
 return useMemo(()=>value=>typeof value==='string'?translateText(value,language || preferredLanguage || 'en'):value,[language,preferredLanguage])
}
