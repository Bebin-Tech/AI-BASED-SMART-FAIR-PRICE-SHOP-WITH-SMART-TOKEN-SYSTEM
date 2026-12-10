import { createContext, useContext, useState } from 'react'
import { useAuth } from './auth'
import { useResourceQuery } from '../hooks/useCustomerQuery'
import { readBooking } from '../services/bookings'
import { shopRoles } from '../routes/roles'

const ShopContext = createContext(null)

export function OperatorShopProvider({ children }) {
  const { session } = useAuth()
  const account = session.account
  const eligible = shopRoles.includes(account.role)
  const directory = useResourceQuery(eligible ? '/operator/shops' : null, readBooking)
  const shops = directory.data || account.shop_ids.map(id => ({ id, name: id, code: '' }))
  const [selected, select] = useState(null)
  const shop = shops.find(entry => entry.id === selected) || shops[0]

  return <ShopContext.Provider value={{ shops, shop, select, directory }}>{children}</ShopContext.Provider>
}

export function useOperatorShop() {
  return useContext(ShopContext)
}
